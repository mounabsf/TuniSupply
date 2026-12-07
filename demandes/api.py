from decimal import Decimal

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import Count, F, Sum
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action, api_view, authentication_classes, permission_classes
from rest_framework.exceptions import PermissionDenied, ValidationError as DRFValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from comptes.authentication import SessionAuthentication401
from comptes.models import Role, role_de
from logistique.batching import planifier_demandes_acceptees
from logistique.models import (
    DEMANDES_MIN_PAR_OPERATION,
    OperationLogistique,
    StatutOperation,
)
from stocks.models import Stock

from .models import Commerce, DemandeAllocation, LigneDemande, Produit, StatutDemande
from .serializers import CommercePositionSerializer, CommerceSerializer, DemandeSerializer, ProduitSerializer
from .services import calculer_affectation, regrouper_demandes_geographiquement


class DemandeViewSet(viewsets.ModelViewSet):
    serializer_class = DemandeSerializer
    authentication_classes = [SessionAuthentication401]
    permission_classes = [IsAuthenticated]
    http_method_names = ["get", "post", "put", "patch", "head", "options"]

    def get_queryset(self):
        qs = (DemandeAllocation.objects.select_related("commerce")
              .prefetch_related("lignes__produit").order_by("-pk"))
        role = role_de(self.request.user)
        if role == Role.COMMERCANT:
            qs = qs.filter(commerce__commercant=self.request.user)
        elif role not in (Role.ADMIN, Role.GROSSISTE):
            return qs.none()
        statut = self.request.query_params.get("statut")
        return qs.filter(statut=statut) if statut else qs

    @action(detail=False, methods=["get", "post"], url_path="affectation")
    @transaction.atomic
    def affectation(self, request):
        if role_de(request.user) not in (Role.ADMIN, Role.GROSSISTE):
            raise PermissionDenied(
                "Le calcul des affectations est réservé aux grossistes et administrateurs."
            )
        demandes = (
            DemandeAllocation.objects.filter(statut=StatutDemande.EN_ATTENTE)
            .select_related("commerce", "commerce__zone")
            .prefetch_related("lignes__produit")
        )
        resultat = calculer_affectation(demandes)

        if request.method == "POST":
            for affectation in resultat["affectations"]:
                demande = DemandeAllocation.objects.select_for_update().get(
                    pk=affectation["demande_id"]
                )
                if demande.statut != StatutDemande.EN_ATTENTE:
                    continue
                total_accorde = Decimal("0")
                for ligne_resultat in affectation["lignes"]:
                    ligne = LigneDemande.objects.select_for_update().get(
                        pk=ligne_resultat["ligne_id"]
                    )
                    quantite = Decimal(ligne_resultat["quantite_accordee"])
                    ligne.quantite_accordee = quantite
                    ligne.save(update_fields=["quantite_accordee"])
                    total_accorde += quantite
                if total_accorde > 0:
                    demande.statut = StatutDemande.ACCEPTEE
                    demande.date_acceptation = timezone.now()
                    demande.grossiste = request.user
                    demande.save(update_fields=[
                        "statut",
                        "date_acceptation",
                        "grossiste",
                    ])
                    planifier_demandes_acceptees()
            resultat["appliquee"] = True
        else:
            resultat["appliquee"] = False
        return Response(resultat)

    def perform_create(self, serializer):
        role = role_de(self.request.user)
        if role not in (Role.COMMERCANT, Role.ADMIN):
            raise PermissionDenied("Seul un commerçant peut créer une demande.")
        commerce = serializer.validated_data["commerce"]
        if role == Role.COMMERCANT and commerce.commercant_id != self.request.user.pk:
            raise PermissionDenied("Vous ne pouvez créer une demande que pour votre commerce.")
        serializer.save(commercant=self.request.user if role == Role.COMMERCANT else commerce.commercant)

    def perform_update(self, serializer):
        role = role_de(self.request.user)
        if role not in (Role.COMMERCANT, Role.ADMIN):
            raise PermissionDenied("Vous ne pouvez pas modifier cette demande.")
        commerce = serializer.validated_data.get(
            "commerce", serializer.instance.commerce
        )
        if role == Role.COMMERCANT and commerce.commercant_id != self.request.user.pk:
            raise PermissionDenied("Vous ne pouvez déplacer une demande que vers votre commerce.")
        serializer.save()

    def update(self, request, *args, **kwargs):
        if not self.get_object().peut_modifier:
            return Response({"detail": "Seule une demande en attente peut être modifiée."}, status=400)
        return super().update(request, *args, **kwargs)

    @action(detail=True, methods=["post"])
    @transaction.atomic
    def statut(self, request, pk=None):
        demande = self.get_object()
        demande = DemandeAllocation.objects.select_for_update().get(pk=demande.pk)
        cibles = {
            "accepter": StatutDemande.ACCEPTEE,
            "cloturer": StatutDemande.LIVREE,
            "annuler": StatutDemande.ANNULEE,
        }
        act = request.data.get("action")
        if act not in cibles:
            return Response({"detail": "Action inconnue."}, status=400)
        if demande.est_terminee:
            return Response({"detail": "Demande déjà terminée."}, status=400)

        role = role_de(request.user)
        if act == "accepter":
            if role not in (Role.ADMIN, Role.GROSSISTE):
                raise PermissionDenied("Seul un grossiste ou un administrateur peut accepter une demande.")
            if demande.statut != StatutDemande.EN_ATTENTE:
                return Response({"detail": "Seule une demande en attente peut être confirmée."}, status=400)
            for ligne in LigneDemande.objects.select_for_update().filter(demande=demande):
                ligne.quantite_accordee = ligne.quantite_demandee
                ligne.save(update_fields=["quantite_accordee"])
            demande.date_acceptation = timezone.now()
            if role == Role.GROSSISTE:
                demande.grossiste = request.user
        elif act == "cloturer":
            if role != Role.COMMERCANT:
                raise PermissionDenied("Seul le commerçant de ce commerce peut confirmer la réception.")
            if demande.statut != StatutDemande.ACCEPTEE:
                return Response({"detail": "La demande doit être acceptée avant de confirmer sa livraison."}, status=400)
            if not OperationLogistique.objects.filter(
                demandes=demande,
                statut_livraison=StatutOperation.EN_COURS,
            ).exists():
                return Response(
                    {"detail": "L'opération logistique liée doit être en cours avant de confirmer la réception."},
                    status=400,
                )

            for ligne in LigneDemande.objects.select_for_update().filter(demande=demande):
                quantite_livree = (
                    ligne.quantite_accordee
                    if demande.statut == StatutDemande.ACCEPTEE
                    else ligne.quantite_demandee
                )
                if quantite_livree <= 0:
                    continue
                stock, _ = Stock.objects.get_or_create(
                    commerce=demande.commerce,
                    produit=ligne.produit,
                    defaults={"quantite": Decimal("0"), "seuil_critique": 0},
                )
                stock = Stock.objects.select_for_update().get(pk=stock.pk)
                stock.quantite += quantite_livree
                stock.save(update_fields=["quantite", "modifie_le"])
                if ligne.quantite_accordee != quantite_livree:
                    ligne.quantite_accordee = quantite_livree
                    ligne.save(update_fields=["quantite_accordee"])
        elif role not in (Role.ADMIN, Role.COMMERCANT):
            raise PermissionDenied("Vous ne pouvez pas annuler cette demande.")
        elif role == Role.COMMERCANT and demande.statut != StatutDemande.EN_ATTENTE:
            return Response(
                {"detail": "Seule une demande en attente peut être annulée par son commerçant."},
                status=400,
            )

        demande.statut = cibles[act]
        champs = ["statut"]
        if demande.grossiste_id:
            champs.append("grossiste")
        if act == "accepter":
            champs.append("date_acceptation")
        demande.save(update_fields=champs)
        if act == "cloturer":
            operations = OperationLogistique.objects.select_for_update().filter(
                demandes=demande,
                statut_livraison=StatutOperation.EN_COURS,
            ).distinct()
            for operation in operations:
                if not operation.demandes.exclude(statut=StatutDemande.LIVREE).exists():
                    try:
                        operation.terminer()
                    except DjangoValidationError as exc:
                        raise DRFValidationError({"detail": " ".join(exc.messages)}) from exc
        operations_creees = (
            planifier_demandes_acceptees()
            if act == "accepter"
            else []
        )
        demande = self.get_queryset().get(pk=demande.pk)
        donnees = self.get_serializer(demande).data
        donnees["operations_creees"] = [str(operation.pk) for operation in operations_creees]
        operation_planifiee = OperationLogistique.objects.filter(
            demandes=demande,
            statut_livraison=StatutOperation.PLANIFIEE,
        ).first()
        donnees["operation_demande_nombre"] = (
            operation_planifiee.demandes.count() if operation_planifiee else None
        )
        donnees["operation_demandes_minimum"] = DEMANDES_MIN_PAR_OPERATION
        return Response(donnees)


class ProduitViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Produit.objects.all()
    serializer_class = ProduitSerializer
    authentication_classes = [SessionAuthentication401]
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        if role_de(self.request.user) not in (Role.ADMIN, Role.COMMERCANT, Role.GROSSISTE):
            return Produit.objects.none()
        return super().get_queryset()


class CommerceViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Commerce.objects.select_related("zone")
    serializer_class = CommerceSerializer
    authentication_classes = [SessionAuthentication401]
    permission_classes = [IsAuthenticated]

    def get_queryset(self):
        role = role_de(self.request.user)
        if role == Role.COMMERCANT:
            return self.queryset.filter(commercant=self.request.user)
        if role in (Role.ADMIN, Role.GROSSISTE):
            return self.queryset
        return self.queryset.none()

    @action(detail=True, methods=["patch"])
    def position(self, request, pk=None):
        """Enregistre la position GPS du commerce (utilisée par le regroupement).

        get_object() passe par get_queryset() : un commerçant ne peut
        modifier que ses propres commerces."""
        commerce = self.get_object()
        serializer = CommercePositionSerializer(commerce, data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(self.get_serializer(commerce).data)


@api_view(["GET", "POST"])
@authentication_classes([SessionAuthentication401])
@permission_classes([IsAuthenticated])
def affectation_stocks(request):
    if role_de(request.user) not in (Role.ADMIN, Role.GROSSISTE):
        raise PermissionDenied(
            "Le calcul des affectations est réservé aux grossistes et administrateurs."
        )
    demandes = (
        DemandeAllocation.objects.filter(statut=StatutDemande.EN_ATTENTE)
        .select_related("commerce", "commerce__zone")
        .prefetch_related("lignes__produit")
    )
    resultat = calculer_affectation(demandes)

    if request.method == "POST":
        with transaction.atomic():
            for affectation in resultat["affectations"]:
                demande = DemandeAllocation.objects.select_for_update().get(
                    pk=affectation["demande_id"]
                )
                if demande.statut != StatutDemande.EN_ATTENTE:
                    continue
                total_accorde = Decimal("0")
                for ligne_resultat in affectation["lignes"]:
                    ligne = LigneDemande.objects.select_for_update().get(
                        pk=ligne_resultat["ligne_id"]
                    )
                    quantite = Decimal(ligne_resultat["quantite_accordee"])
                    ligne.quantite_accordee = quantite
                    ligne.save(update_fields=["quantite_accordee"])
                    total_accorde += quantite
                if total_accorde > 0:
                    demande.statut = StatutDemande.ACCEPTEE
                    demande.date_acceptation = timezone.now()
                    demande.grossiste = request.user
                    demande.save(update_fields=[
                        "statut",
                        "date_acceptation",
                        "grossiste",
                    ])
            planifier_demandes_acceptees()
        resultat["appliquee"] = True
    else:
        resultat["appliquee"] = False
    return Response(resultat)

@api_view(["GET"])
@authentication_classes([SessionAuthentication401])
@permission_classes([IsAuthenticated])
def regroupement(request):
    if role_de(request.user) not in (Role.ADMIN, Role.GROSSISTE):
        raise PermissionDenied("Le regroupement des demandes est réservé aux grossistes et administrateurs.")
    try:
        rayon = float(request.query_params.get("rayon_km", 2))
        minimum = int(request.query_params.get("min_commerces", 3))
        return Response(regrouper_demandes_geographiquement(rayon_km=rayon, min_commerces=minimum))
    except (ValueError, TypeError) as erreur:
        message = str(erreur)
        if "could not convert" in message or "invalid literal" in message:
            message = "Paramètres invalides : rayon_km et min_commerces doivent être des nombres."
        return Response({"erreur": message}, status=status.HTTP_400_BAD_REQUEST)

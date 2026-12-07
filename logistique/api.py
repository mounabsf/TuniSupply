from rest_framework import serializers, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from django.db.models import F

from comptes.models import Role
from comptes.authentication import SessionAuthentication401
from comptes.permissions import IsAdminOrLogistician
from demandes.models import DemandeAllocation, StatutDemande, ZoneGeographique
from .models import DEMANDES_MIN_PAR_OPERATION, OperationLogistique, StatutOperation
from .ordonnancement import proposer_ordre_operations
from .serializers import LogisticienSerializer, OperationLogistiqueSerializer

User = get_user_model()


class LogisticienViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = LogisticienSerializer
    authentication_classes = [SessionAuthentication401]
    permission_classes = [IsAdminOrLogistician]
    queryset = (
        User.objects.filter(profil__role=Role.LOGISTICIEN, is_active=True)
        .select_related("profil")
        .order_by("first_name", "last_name", "username")
    )


class ZoneDesserteSerializer(serializers.ModelSerializer):
    class Meta:
        model = ZoneGeographique
        fields = ["id", "nom", "gouvernorat"]


class ZoneDesserteViewSet(viewsets.ReadOnlyModelViewSet):
    serializer_class = ZoneDesserteSerializer
    authentication_classes = [SessionAuthentication401]
    permission_classes = [IsAdminOrLogistician]
    queryset = ZoneGeographique.objects.all().order_by("gouvernorat", "nom")


class OperationLogistiqueViewSet(viewsets.ModelViewSet):
    serializer_class = OperationLogistiqueSerializer
    authentication_classes = [SessionAuthentication401]
    permission_classes = [IsAdminOrLogistician]
    http_method_names = ["get", "post", "put", "head", "options"]

    def get_queryset(self):
        queryset = (
            OperationLogistique.objects.select_related(
                "logisticien__profil",
                "centre_depart",
            )
            .prefetch_related(
                "ressources__centre",
                "ressource_allocations__ressource",
                "demandes__commerce",
                "demandes__lignes__produit",
            )
            .order_by(F("ordre_planifie").asc(nulls_last=True), "date_prevue", "id_operation")
        )
        statut = self.request.query_params.get("statut")
        if statut:
            queryset = queryset.filter(statut_livraison=statut)
        return queryset

    @action(detail=False, methods=["get"], url_path="ordre-propose")
    def ordre_propose(self, request):
        return Response(proposer_ordre_operations())

    @action(detail=False, methods=["get"], url_path="demandes-disponibles")
    def demandes_disponibles(self, request):
        operation = None
        operation_id = request.query_params.get("operation")
        if operation_id:
            try:
                operation = OperationLogistique.objects.get(pk=operation_id)
            except (DjangoValidationError, OperationLogistique.DoesNotExist, ValueError):
                return Response({"detail": "Opération introuvable."}, status=400)
            if not operation.peut_modifier:
                return Response(
                    {"detail": "Les demandes ne peuvent être affectées qu’à une opération planifiée."},
                    status=400,
                )

        operations_actives = OperationLogistique.objects.filter(
            statut_livraison__in=[
                StatutOperation.PLANIFIEE,
                StatutOperation.EN_COURS,
                StatutOperation.TERMINEE,
            ]
        )
        if operation:
            operations_actives = operations_actives.exclude(pk=operation.pk)

        demandes_affectees = operations_actives.filter(
            demandes__isnull=False
        ).values("demandes__id")
        demandes = DemandeAllocation.objects.filter(
            statut=StatutDemande.ACCEPTEE,
        ).exclude(pk__in=demandes_affectees)
        if operation:
            demandes = demandes | operation.demandes.filter(statut=StatutDemande.ACCEPTEE)
        demandes = (
            demandes.distinct()
            .select_related("commerce__zone")
            .prefetch_related("lignes__produit")
            .order_by("commerce__nom_boutique", "pk")
        )

        return Response([
            {
                "id": demande.pk,
                "commerce_nom": demande.commerce.nom_boutique,
                "zone_id": demande.commerce.zone_id,
                "zone_nom": demande.commerce.zone.nom,
                "gouvernorat": demande.commerce.zone.gouvernorat,
                "lignes": [
                    {
                        "produit_nom": ligne.produit.nom,
                        "quantite": str(ligne.quantite_accordee),
                    }
                    for ligne in demande.lignes.all()
                ],
            }
            for demande in demandes
        ])

    @action(detail=True, methods=["post"], url_path="appliquer-proposition")
    @transaction.atomic
    def appliquer_proposition(self, request, pk=None):
        operation = self.get_object()
        if operation.statut_livraison != StatutOperation.PLANIFIEE:
            return Response(
                {"detail": "Seule une tournée planifiée peut utiliser une proposition."},
                status=400,
            )

        proposition = next(
            (item for item in proposer_ordre_operations() if item["id"] == str(operation.pk)),
            None,
        )
        if proposition is None:
            return Response(
                {"detail": "Cette tournée n'est plus présente dans les propositions."},
                status=404,
            )

        rang = proposition["rang_propose"]
        rangs_utilises = set(
            OperationLogistique.objects.filter(
                statut_livraison=StatutOperation.PLANIFIEE,
                ordre_planifie__isnull=False,
            )
            .exclude(pk=operation.pk)
            .values_list("ordre_planifie", flat=True)
        )
        while rang in rangs_utilises:
            rang += 1
        operation.ordre_planifie = rang
        operation.save(update_fields=["ordre_planifie"])
        return Response({
            "detail": "La proposition de cette tournée est maintenant active.",
            "ordre_planifie": rang,
        })

    @transaction.atomic
    def update(self, request, *args, **kwargs):
        operation = self.get_object()
        if not operation.peut_modifier:
            return Response(
                {"detail": "Seule une opération planifiée peut être modifiée."},
                status=400,
            )
        return super().update(request, *args, **kwargs)

    @transaction.atomic
    def create(self, request, *args, **kwargs):
        return super().create(request, *args, **kwargs)

    @action(detail=True, methods=["post"])
    def annuler(self, request, pk=None):
        operation = self.get_object()
        if not operation.peut_annuler:
            return Response(
                {"detail": "Seule une opération qui n'a pas commencé peut être annulée."},
                status=400,
            )
        operation.statut_livraison = StatutOperation.ANNULEE
        operation.ordre_planifie = None
        operation.save(update_fields=["statut_livraison", "ordre_planifie"])
        return Response(self.get_serializer(operation).data)

    @action(detail=True, methods=["post"])
    def demarrer(self, request, pk=None):
        operation = self.get_object()
        if operation.statut_livraison != StatutOperation.PLANIFIEE:
            return Response(
                {"detail": "Seule une opération planifiée peut être démarrée."},
                status=400,
            )
        if operation.demandes.count() < DEMANDES_MIN_PAR_OPERATION:
            return Response(
                {
                    "detail": (
                        f"Au moins {DEMANDES_MIN_PAR_OPERATION} demandes liées sont "
                        "requises pour démarrer l’opération."
                    )
                },
                status=400,
            )
        if not operation.logisticien_id or not operation.centre_depart_id:
            return Response(
                {"detail": "Un logisticien et un centre de départ sont requis."},
                status=400,
            )
        if not operation.ressources_sont_allouees:
            return Response(
                {"detail": "Une quantité doit être affectée à chaque lot sélectionné."},
                status=400,
            )
        if not operation.ressources_sont_utilisables:
            return Response(
                {"detail": "Un lot affecté est périmé, non conforme ou ne couvre plus les réservations."},
                status=400,
            )
        if not operation.ressources_couvrent_demandes:
            return Response(
                {"detail": "Les quantités affectées ne couvrent pas les produits des demandes."},
                status=400,
            )
        operation.statut_livraison = StatutOperation.EN_COURS
        operation.ordre_planifie = None
        operation.save(update_fields=["statut_livraison", "ordre_planifie"])
        return Response(self.get_serializer(operation).data)

    @action(detail=True, methods=["post"])
    def terminer(self, request, pk=None):
        operation = self.get_object()
        if operation.statut_livraison != StatutOperation.EN_COURS:
            return Response(
                {"detail": "Seule une opération en cours peut être terminée."},
                status=400,
            )
        if operation.demandes.exclude(statut=StatutDemande.LIVREE).exists():
            return Response(
                {"detail": "Chaque commerce lié doit confirmer la réception avant la fin de l'opération."},
                status=400,
            )
        if not operation.ressources_sont_allouees:
            return Response(
                {"detail": "Une quantité doit être affectée à chaque lot sélectionné."},
                status=400,
            )
        try:
            operation.terminer()
        except DjangoValidationError as exc:
            return Response({"detail": " ".join(exc.messages)}, status=400)
        return Response(self.get_serializer(operation).data)

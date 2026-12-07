from decimal import Decimal

from django.db import transaction
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import mixins, serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.response import Response
from rest_framework.views import APIView

from comptes.authentication import SessionAuthentication401
from comptes.models import Role, role_de
from demandes.models import DemandeAllocation, LigneDemande, Produit, StatutDemande

from .models import (
    AffectationStock,
    LigneAffectationStock,
    InventairePhysique,
    MouvementStock,
    Stock,
    TypeMouvementStock,
)
from .permissions import CanRunStockAllocations, StockPermission
from .serializers import (
    InventairePhysiqueSerializer,
    MouvementStockSerializer,
    ParametresProduitStockSerializer,
    StockSerializer,
)
from .services import annoter_rythme_vente, calculer_previsualisation_affectations


class StockViewSet(viewsets.ModelViewSet):
    serializer_class = StockSerializer
    authentication_classes = [SessionAuthentication401]
    permission_classes = [StockPermission]
    queryset = Stock.objects.select_related("commerce", "commerce__zone", "produit")

    def get_queryset(self):
        queryset = annoter_rythme_vente(
            super().get_queryset().filter(actif=True, produit__actif=True)
        )
        role = role_de(self.request.user)
        if role == Role.COMMERCANT:
            queryset = queryset.filter(commerce__commercant=self.request.user)
        elif role not in (Role.ADMIN, Role.INSPECTEUR, Role.GROSSISTE):
            return queryset.none()

        params = self.request.query_params
        filtres = (
            ("commerce", "commerce_id"),
            ("zone", "commerce__zone__nom"),
            ("gouvernorat", "commerce__zone__gouvernorat"),
        )
        for param, field in filtres:
            valeur = params.get(param)
            if valeur:
                if param == "commerce":
                    try:
                        valeur = serializers.IntegerField(min_value=1).run_validation(
                            valeur
                        )
                    except serializers.ValidationError:
                        raise serializers.ValidationError(
                            {"commerce": "Identifiant de commerce invalide."}
                        )
                queryset = queryset.filter(**{field: valeur})
        return queryset

    def perform_create(self, serializer):
        commerce = serializer.validated_data["commerce"]
        produit = serializer.validated_data["produit"]
        if (
            role_de(self.request.user) == Role.COMMERCANT
            and commerce.commercant_id != self.request.user.pk
        ):
            raise PermissionDenied("Vous ne pouvez gérer que les stocks de vos commerces.")
        if not produit.actif:
            raise ValidationError({"produit": "Ce produit est archivé."})
        if produit.indisponible_national:
            raise ValidationError(
                {"produit": "Ce produit est temporairement indisponible au niveau national."}
            )
        with transaction.atomic():
            stock = serializer.save()
            if stock.quantite:
                MouvementStock.objects.create(
                    stock=stock,
                    commerce=stock.commerce,
                    produit=stock.produit,
                    type_mouvement=TypeMouvementStock.ENTREE,
                    quantite=stock.quantite,
                    stock_avant=0,
                    stock_apres=stock.quantite,
                    motif="Stock initial",
                    auteur=self.request.user,
                )

    def perform_update(self, serializer):
        with transaction.atomic():
            stock = Stock.objects.select_for_update().get(
                pk=serializer.instance.pk, actif=True
            )
            commerce = serializer.validated_data.get("commerce", stock.commerce)
            if (
                role_de(self.request.user) == Role.COMMERCANT
                and commerce.commercant_id != self.request.user.pk
            ):
                raise PermissionDenied(
                    "Vous ne pouvez gérer que les stocks de vos commerces."
                )
            produit = serializer.validated_data.get("produit", stock.produit)
            if not produit.actif:
                raise ValidationError({"produit": "Ce produit est archivé."})
            if commerce.pk != stock.commerce_id or produit.pk != stock.produit_id:
                raise ValidationError(
                    {
                        "detail": (
                            "Pour changer de commerce ou de produit, retirez ce stock "
                            "et créez une nouvelle entrée."
                        )
                    }
                )
            avant = stock.quantite
            nouvelle_quantite = serializer.validated_data.get("quantite", avant)
            if produit.indisponible_national and nouvelle_quantite > avant:
                raise ValidationError(
                    {"quantite": "Un produit en rupture nationale ne peut pas être réapprovisionné."}
                )
            serializer.instance = stock
            stock = serializer.save()
            ecart = stock.quantite - avant
            if ecart:
                MouvementStock.objects.create(
                    stock=stock,
                    commerce=stock.commerce,
                    produit=stock.produit,
                    type_mouvement=TypeMouvementStock.AJUSTEMENT,
                    quantite=ecart,
                    stock_avant=avant,
                    stock_apres=stock.quantite,
                    motif="Ajustement manuel du stock",
                    auteur=self.request.user,
                )

    def perform_destroy(self, instance):
        instance.actif = False
        instance.save(update_fields=["actif", "modifie_le"])

    @action(
        detail=False,
        methods=["patch"],
        url_path=r"produits/(?P<produit_id>[^/.]+)",
    )
    def modifier_parametres_produit(self, request, produit_id=None):
        if role_de(request.user) != Role.ADMIN:
            raise PermissionDenied(
                "Seul un administrateur peut modifier les paramètres nationaux."
            )
        produit = get_object_or_404(Produit, pk=produit_id)
        rupture_avant = produit.indisponible_national
        serializer = ParametresProduitStockSerializer(
            produit, data=request.data, partial=True
        )
        serializer.is_valid(raise_exception=True)
        produit = serializer.save()
        if rupture_avant != produit.indisponible_national:
            produit.rupture_modifiee_le = timezone.now()
            if not produit.indisponible_national:
                produit.motif_rupture = ""
            produit.save(update_fields=["rupture_modifiee_le", "motif_rupture"])
        return Response(ParametresProduitStockSerializer(produit).data)


class MouvementStockViewSet(
    mixins.ListModelMixin, mixins.CreateModelMixin, viewsets.GenericViewSet
):
    serializer_class = MouvementStockSerializer
    authentication_classes = [SessionAuthentication401]
    permission_classes = [StockPermission]
    queryset = MouvementStock.objects.select_related(
        "stock", "commerce", "produit", "auteur"
    )

    def get_queryset(self):
        queryset = super().get_queryset()
        role = role_de(self.request.user)
        if role == Role.COMMERCANT:
            queryset = queryset.filter(commerce__commercant=self.request.user)
        elif role not in (Role.ADMIN, Role.INSPECTEUR, Role.GROSSISTE):
            return queryset.none()
        commerce = self.request.query_params.get("commerce")
        produit = self.request.query_params.get("produit")
        type_mouvement = self.request.query_params.get("type_mouvement")
        if commerce:
            queryset = queryset.filter(commerce_id=commerce)
        if produit:
            queryset = queryset.filter(produit_id=produit)
        if type_mouvement:
            queryset = queryset.filter(type_mouvement=type_mouvement)
        return queryset

    def perform_create(self, serializer):
        commerce = serializer.validated_data["commerce"]
        produit = serializer.validated_data["produit"]
        if not produit.actif:
            raise ValidationError({"produit": "Ce produit est archivé."})
        if (
            role_de(self.request.user) == Role.COMMERCANT
            and commerce.commercant_id != self.request.user.pk
        ):
            raise PermissionDenied("Vous ne pouvez gérer que les stocks de vos commerces.")
        deltas = {
            TypeMouvementStock.ENTREE: 1,
            TypeMouvementStock.VENTE: -1,
            TypeMouvementStock.SORTIE: -1,
            TypeMouvementStock.AJUSTEMENT: 1,
        }
        type_mouvement = serializer.validated_data["type_mouvement"]
        quantite = serializer.validated_data["quantite"]
        with transaction.atomic():
            try:
                stock = Stock.objects.select_for_update().get(
                    commerce=commerce, produit=produit, actif=True
                )
            except Stock.DoesNotExist:
                raise ValidationError(
                    {"stock": "Aucun stock actif n'existe pour ce commerce et ce produit."}
                )
            avant = stock.quantite
            if (
                type_mouvement == TypeMouvementStock.ENTREE
                and produit.indisponible_national
            ):
                raise ValidationError(
                    {"produit": "Un produit en rupture nationale ne peut pas être réapprovisionné."}
                )
            ecart = deltas[type_mouvement] * quantite
            apres = avant + ecart
            if apres < 0:
                raise ValidationError(
                    {"quantite": "La quantité demandée dépasse le stock disponible."}
                )
            stock.quantite = apres
            stock.save(update_fields=["quantite", "modifie_le"])
            serializer.save(
                stock=stock,
                auteur=self.request.user,
                stock_avant=avant,
                stock_apres=apres,
            )


class InventairePhysiqueViewSet(
    mixins.ListModelMixin,
    mixins.RetrieveModelMixin,
    mixins.CreateModelMixin,
    viewsets.GenericViewSet,
):
    serializer_class = InventairePhysiqueSerializer
    authentication_classes = [SessionAuthentication401]
    permission_classes = [StockPermission]
    queryset = InventairePhysique.objects.select_related(
        "commerce", "auteur"
    ).prefetch_related("lignes__produit")

    def get_queryset(self):
        queryset = super().get_queryset()
        role = role_de(self.request.user)
        if role == Role.COMMERCANT:
            queryset = queryset.filter(commerce__commercant=self.request.user)
        elif role not in (Role.ADMIN, Role.INSPECTEUR):
            return queryset.none()
        commerce = self.request.query_params.get("commerce")
        if commerce:
            queryset = queryset.filter(commerce_id=commerce)
        return queryset

    def perform_create(self, serializer):
        commerce = serializer.validated_data["commerce"]
        if (
            role_de(self.request.user) == Role.COMMERCANT
            and commerce.commercant_id != self.request.user.pk
        ):
            raise PermissionDenied(
                "Vous ne pouvez inventorier que vos propres commerces."
            )
        date_inventaire = serializer.validated_data.get(
            "date_inventaire", timezone.localdate()
        )
        if InventairePhysique.objects.filter(
            commerce=commerce, date_inventaire=date_inventaire
        ).exists():
            raise ValidationError(
                {"date_inventaire": "Un inventaire existe déjà pour ce commerce à cette date."}
            )
        serializer.save()


class AffectationStockView(APIView):
    authentication_classes = [SessionAuthentication401]
    permission_classes = [CanRunStockAllocations]

    def get(self, request):
        return Response(calculer_previsualisation_affectations())

    def post(self, request):
        with transaction.atomic():
            apercu = calculer_previsualisation_affectations()
            produits = apercu["produits"]
            if not any(produit["quantite_attribuee"] for produit in produits):
                return Response(
                    {"detail": "Aucune affectation n'est possible avec les stocks disponibles."},
                    status=status.HTTP_400_BAD_REQUEST,
                )

            affectation = AffectationStock.objects.create(auteur=request.user)
            lignes_demande_ids = {
                ligne["demande_ligne_id"]
                for produit in produits
                for commerce in produit["commerces"]
                for ligne in commerce["lignes_demande"]
            }
            lignes_demande = {
                ligne.pk: ligne
                for ligne in LigneDemande.objects.select_for_update()
                .filter(pk__in=lignes_demande_ids)
                .select_related("demande")
            }

            for produit_data in produits:
                produit = get_object_or_404(
                    Produit.objects.select_for_update(),
                    pk=produit_data["produit_id"],
                    indisponible_national=False,
                )
                commerces_destinataires = [
                    commerce_data["commerce_id"]
                    for commerce_data in produit_data["commerces"]
                ]
                stocks_sources = list(
                    Stock.objects.select_for_update()
                    .filter(actif=True, produit=produit, quantite__gt=0)
                    .exclude(commerce_id__in=commerces_destinataires)
                    .select_related("commerce")
                    .order_by("commerce_id", "pk")
                )
                surplus = {
                    stock.pk: max(
                        0, stock.quantite - stock.seuil_critique_effectif
                    )
                    for stock in stocks_sources
                }
                for commerce_data in produit_data["commerces"]:
                    reste = commerce_data["quantite_attribuee"]
                    if not reste:
                        continue
                    commerce_id = commerce_data["commerce_id"]
                    stock_destination, _ = Stock.objects.get_or_create(
                        commerce_id=commerce_id,
                        produit=produit,
                        actif=True,
                        defaults={
                            "quantite": 0,
                            "seuil_critique": produit.seuil_alerte,
                        },
                    )
                    stock_destination = Stock.objects.select_for_update().get(
                        pk=stock_destination.pk
                    )
                    besoins_lignes = {
                        ligne["demande_ligne_id"]: ligne["quantite"]
                        for ligne in commerce_data["lignes_demande"]
                    }
                    for source in stocks_sources:
                        disponible = surplus[source.pk]
                        if disponible <= 0:
                            continue
                        quantite = min(reste, disponible)
                        if source.commerce_id != commerce_id:
                            avant_source = source.quantite
                            source.quantite -= quantite
                            source.save(update_fields=["quantite", "modifie_le"])
                            avant_destination = stock_destination.quantite
                            stock_destination.quantite += quantite
                            stock_destination.save(
                                update_fields=["quantite", "modifie_le"]
                            )
                            MouvementStock.objects.create(
                                stock=source,
                                commerce=source.commerce,
                                produit=produit,
                                type_mouvement=TypeMouvementStock.TRANSFERT_SORTANT,
                                quantite=quantite,
                                stock_avant=avant_source,
                                stock_apres=source.quantite,
                                motif=f"Affectation #{affectation.pk}",
                                auteur=request.user,
                            )
                            MouvementStock.objects.create(
                                stock=stock_destination,
                                commerce=stock_destination.commerce,
                                produit=produit,
                                type_mouvement=TypeMouvementStock.TRANSFERT_ENTRANT,
                                quantite=quantite,
                                stock_avant=avant_destination,
                                stock_apres=stock_destination.quantite,
                                motif=f"Affectation #{affectation.pk}",
                                auteur=request.user,
                            )
                        a_tracer = quantite
                        for ligne_id in sorted(besoins_lignes):
                            quantite_ligne = min(
                                a_tracer, besoins_lignes[ligne_id]
                            )
                            if quantite_ligne:
                                LigneAffectationStock.objects.create(
                                    affectation=affectation,
                                    demande_ligne_id=ligne_id,
                                    stock_source=source,
                                    stock_destination=stock_destination,
                                    quantite=quantite_ligne,
                                    jours_couverture_priorite=commerce_data[
                                        "jours_couverture"
                                    ],
                                )
                                besoins_lignes[ligne_id] -= quantite_ligne
                                a_tracer -= quantite_ligne
                            if not a_tracer:
                                break
                        surplus[source.pk] -= quantite
                        reste -= quantite
                        if reste == 0:
                            break
                    if reste:
                        raise ValidationError(
                            {"detail": "Le stock disponible a changé, relancez l'aperçu."}
                        )
                    for ligne_data in commerce_data["lignes_demande"]:
                        ligne = lignes_demande[ligne_data["demande_ligne_id"]]
                        ligne.quantite_accordee += Decimal(ligne_data["quantite"])
                        ligne.save(update_fields=["quantite_accordee"])

            demande_ids = {ligne.demande_id for ligne in lignes_demande.values()}
            for demande in DemandeAllocation.objects.filter(pk__in=demande_ids):
                lignes = list(demande.lignes.all())
                if lignes and all(
                    ligne.quantite_accordee >= ligne.quantite_demandee
                    for ligne in lignes
                ):
                    demande.statut = StatutDemande.ACCEPTEE
                    demande.save(update_fields=["statut"])

        return Response(
            {
                "id": affectation.pk,
                "cree_le": affectation.cree_le,
                "produits": produits,
            },
            status=status.HTTP_201_CREATED,
        )

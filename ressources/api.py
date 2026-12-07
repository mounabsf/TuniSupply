from django.utils import timezone
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from .models import CentreDistribution, EtatLot, RessourceSubventionnee, SeuilStock
from .serializers import (
    CentreDistributionSerializer,
    RessourceSubventionneeSerializer,
    SeuilStockSerializer,
)
from .analyse import (
    CentreInfo,
    LotInfo,
    calculer_alertes_penurie,
    detecter_incoherences,
    resume_par_niveau,
)

# TEMPORAIRE (développement) : pas d'authentification, comme dans le module Demandes,
# en attendant le login du groupe.


class RessourceSubventionneeViewSet(viewsets.ModelViewSet):
    """CRUD des lots : ajouter, modifier (quantité/prix), consulter, supprimer."""
    serializer_class = RessourceSubventionneeSerializer
    authentication_classes = []
    permission_classes = [AllowAny]

    def get_queryset(self):
        qs = RessourceSubventionnee.objects.select_related("centre").order_by("-pk")
        params = self.request.query_params

        centre = params.get("centre")
        if centre and centre.isdigit():
            qs = qs.filter(centre_id=centre)

        etat = params.get("etat")
        aujourdhui = timezone.localdate()
        if etat == EtatLot.PERIME:
            qs = qs.filter(date_peremption__lt=aujourdhui)
        elif etat == EtatLot.NON_CONFORME:
            qs = qs.filter(conforme=False).exclude(date_peremption__lt=aujourdhui)
        elif etat == EtatLot.CONFORME:
            qs = qs.filter(conforme=True).exclude(date_peremption__lt=aujourdhui)
        return qs

    @action(detail=False, methods=["get"])
    def resume(self, request):
        """Chiffres globaux, tous centres confondus (pour le tableau de bord)."""
        lots = list(RessourceSubventionnee.objects.select_related("centre"))
        return Response({
            "nb_lots": len(lots),
            "nb_conformes": sum(1 for l in lots if l.etat == EtatLot.CONFORME),
            "nb_non_conformes": sum(1 for l in lots if l.etat == EtatLot.NON_CONFORME),
            "nb_perimes": sum(1 for l in lots if l.etat == EtatLot.PERIME),
            "valeur_totale": sum((l.valeur_totale for l in lots), 0),
        })


class CentreDistributionViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = CentreDistribution.objects.all()
    serializer_class = CentreDistributionSerializer
    authentication_classes = []
    permission_classes = [AllowAny]


class SeuilStockViewSet(viewsets.ModelViewSet):
    queryset = SeuilStock.objects.all()
    serializer_class = SeuilStockSerializer
    authentication_classes = []
    permission_classes = [AllowAny]


def _lot_infos():
    return [
        LotInfo(
            id=lot.id,
            id_lot=lot.id_lot,
            centre_id=lot.centre_id,
            centre_nom=lot.centre.nom,
            type_ressource=lot.type_ressource,
            quantite=lot.quantite_totale_lot,
            date_peremption=lot.date_peremption,
            conforme=lot.conforme,
        )
        for lot in RessourceSubventionnee.objects.select_related("centre")
    ]


class RessourceAnalyseViewSet(viewsets.ViewSet):
    authentication_classes = []
    permission_classes = [AllowAny]

    @action(detail=False, methods=["get"], url_path="alertes")
    def alertes(self, request):
        aujourdhui = timezone.localdate()
        seuils = {
            seuil.type_ressource: seuil.seuil_critique
            for seuil in SeuilStock.objects.all()
        }
        alertes, sans_seuil = calculer_alertes_penurie(_lot_infos(), seuils, aujourdhui)
        return Response({
            "alertes": alertes,
            "types_sans_seuil": sans_seuil,
            "resume": resume_par_niveau(alertes),
            "nb_seuils": len(seuils),
            "horizon_jours": 30,
        })

    @action(detail=False, methods=["get"], url_path="incoherences")
    def incoherences(self, request):
        lots = _lot_infos()
        centres = [
            CentreInfo(
                id=centre.id,
                nom=centre.nom,
                capacite=centre.capacite_stockage,
            )
            for centre in CentreDistribution.objects.all()
        ]
        incoherences = detecter_incoherences(lots, centres, timezone.localdate())
        return Response({
            "incoherences": incoherences,
            "resume": resume_par_niveau(incoherences),
            "nb_lots_analyses": len(lots),
            "nb_centres_analyses": len(centres),
            "regles": [
                {"code": "DEPASSEMENT_CAPACITE", "titre": "Dépassement de capacité"},
                {"code": "QUANTITE_ABERRANTE", "titre": "Volume de lot aberrant"},
                {"code": "DOUBLE_SAISIE", "titre": "Doublon probable"},
                {"code": "VOLUME_NON_UTILISABLE", "titre": "Volume enregistré ≠ volume utilisable"},
            ],
        })
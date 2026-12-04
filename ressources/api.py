from django.utils import timezone
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView

from . import analyse
from .models import CentreDistribution, EtatLot, RessourceSubventionnee, SeuilStock
from .serializers import (CentreDistributionSerializer, RessourceSubventionneeSerializer,
                          SeuilStockSerializer)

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
    """CRUD des seuils critiques (un seuil par type de ressource)."""
    queryset = SeuilStock.objects.all()
    serializer_class = SeuilStockSerializer
    authentication_classes = []
    permission_classes = [AllowAny]


def _lots_et_centres():
    """Convertit les données de la base en objets simples pour le moteur d'analyse."""
    lots = [
        analyse.LotInfo(id=l.id, id_lot=l.id_lot, centre_id=l.centre_id, centre_nom=l.centre.nom,
                        type_ressource=l.type_ressource, quantite=l.quantite_totale_lot,
                        date_peremption=l.date_peremption, conforme=l.conforme)
        for l in RessourceSubventionnee.objects.select_related("centre")
    ]
    centres = [analyse.CentreInfo(id=c.id, nom=c.nom, capacite=c.capacite_stockage)
               for c in CentreDistribution.objects.all()]
    return lots, centres


class AlertesPenurieView(APIView):
    """Suivi des stocks globaux : alertes de pénurie générées en temps réel (aucune IA, règles métier)."""
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        lots, _ = _lots_et_centres()
        seuils = {s.type_ressource: s.seuil_critique for s in SeuilStock.objects.all()}
        alertes, sans_seuil = analyse.calculer_alertes_penurie(lots, seuils, timezone.localdate())
        return Response({
            "alertes": alertes,
            "resume": analyse.resume_par_niveau(alertes),
            "types_sans_seuil": sans_seuil,
            "nb_seuils": len(seuils),
            "horizon_jours": analyse.HORIZON_JOURS,
            "regles": analyse.REGLES_ALERTES,
        })


class IncoherencesVolumeView(APIView):
    """Détection d'incohérences de volume dans les stocks de gros (aucune IA, règles métier)."""
    authentication_classes = []
    permission_classes = [AllowAny]

    def get(self, request):
        lots, centres = _lots_et_centres()
        incoherences = analyse.detecter_incoherences(lots, centres, timezone.localdate())
        return Response({
            "incoherences": incoherences,
            "resume": analyse.resume_par_niveau(incoherences),
            "nb_lots_analyses": len(lots),
            "nb_centres_analyses": len(centres),
            "regles": analyse.REGLES_INCOHERENCES,
        })
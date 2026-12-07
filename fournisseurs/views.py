from django.utils import timezone
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from .models import Fournisseur
from .matching import ZoneInconnue, recommander_grossistes
from .serializers import (
    FournisseurSerializer, LivraisonSerializer, RecommandationParamsSerializer, StatutSerializer,
)


class FournisseurViewSet(
    mixins.ListModelMixin,
    mixins.CreateModelMixin,
    mixins.RetrieveModelMixin,
    mixins.UpdateModelMixin,
    viewsets.GenericViewSet,
):
    """Pas de suppression : un fournisseur s'archive, son historique reste conservé."""

    serializer_class = FournisseurSerializer

    def get_queryset(self):
        qs = Fournisseur.objects.all()
        # La liste exclut les archivés, sauf avec ?archives=true.
        if self.action == "list":
            qs = qs.filter(est_archive=self.request.query_params.get("archives") == "true")
            statut = self.request.query_params.get("statut")
            if statut in Fournisseur.Statut.values:
                qs = qs.filter(statut=statut)
        return qs

    def perform_update(self, serializer):
        if serializer.instance.est_archive:
            raise ValidationError({"detail": "Un fournisseur archivé ne peut plus être modifié."})
        serializer.save()

    # 7.3 - PUT /api/fournisseurs/<id>/statut/
    @action(detail=True, methods=["put"], url_path="statut")
    def statut(self, request, pk=None):
        fournisseur = self.get_object()
        if fournisseur.est_archive:
            return Response(
                {"detail": "Un fournisseur archivé ne peut plus être modifié."},
                status=status.HTTP_400_BAD_REQUEST,
            )
        serializer = StatutSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        fournisseur.statut = serializer.validated_data["statut"]
        fournisseur.save(update_fields=["statut"])
        return Response(self.get_serializer(fournisseur).data)

    # 7.4 - POST /api/fournisseurs/<id>/archiver/
    @action(detail=True, methods=["post"], url_path="archiver")
    def archiver(self, request, pk=None):
        fournisseur = self.get_object()
        if fournisseur.est_archive:
            return Response({"detail": "Ce fournisseur est déjà archivé."}, status=status.HTTP_400_BAD_REQUEST)
        fournisseur.est_archive = True
        fournisseur.date_archivage = timezone.now()
        fournisseur.statut = Fournisseur.Statut.INACTIF
        fournisseur.save(update_fields=["est_archive", "date_archivage", "statut"])
        return Response(self.get_serializer(fournisseur).data)

    # 7.2 - GET /api/fournisseurs/<id>/livraisons/
    @action(detail=True, methods=["get"], url_path="livraisons")
    def livraisons(self, request, pk=None):
        fournisseur = self.get_object()
        return Response(LivraisonSerializer(fournisseur.livraisons.all(), many=True).data)

    # 7.5 - GET /api/fournisseurs/recommandation/?zone=Sfax&quantite=1200&limite=5
    @action(detail=False, methods=["get"], url_path="recommandation")
    def recommandation(self, request):
        params = RecommandationParamsSerializer(data=request.query_params)
        params.is_valid(raise_exception=True)
        try:
            resultat = recommander_grossistes(**params.validated_data)
        except ZoneInconnue as exc:
            return Response({"zone": [str(exc)]}, status=status.HTTP_400_BAD_REQUEST)
        return Response(resultat)
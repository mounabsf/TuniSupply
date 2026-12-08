from django.utils import timezone
from django.db import transaction
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from comptes.authentication import SessionAuthentication401
from comptes.permissions import IsAdminOrLogistician

from .models import Fournisseur
from .matching import ZoneInconnue, recommander_grossistes
from .serializers import (
    FournisseurSerializer,
    LivraisonSerializer,
    RecommandationParamsSerializer,
    ReceptionLivraisonSerializer,
    StatutSerializer,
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
    authentication_classes = [SessionAuthentication401]
    permission_classes = [IsAdminOrLogistician]

    def perform_update(self, serializer):
        if serializer.instance.est_archive:
            raise ValidationError({"detail": "Un fournisseur archivé ne peut plus être modifié."})
        serializer.save()

    def get_queryset(self):
        qs = Fournisseur.objects.all()
        # La liste exclut les archivés, sauf avec ?archives=true.
        if self.action == "list" and self.request.query_params.get("archives") != "true":
            qs = qs.filter(est_archive=False)
        return qs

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
    @action(detail=True, methods=["get", "post"], url_path="livraisons")
    @transaction.atomic
    def livraisons(self, request, pk=None):
        fournisseur = self.get_object()
        if request.method == "POST":
            if fournisseur.est_archive or fournisseur.statut in (
                Fournisseur.Statut.SUSPENDU,
                Fournisseur.Statut.INACTIF,
            ):
                return Response(
                    {"detail": "Ce fournisseur ne peut pas enregistrer de nouvelle livraison."},
                    status=status.HTTP_400_BAD_REQUEST,
                )
            serializer = ReceptionLivraisonSerializer(data=request.data)
            serializer.is_valid(raise_exception=True)
            livraison = serializer.save(fournisseur=fournisseur)
            return Response(LivraisonSerializer(livraison).data, status=status.HTTP_201_CREATED)
        livraisons = fournisseur.livraisons.select_related("ressource__centre").all()
        return Response(LivraisonSerializer(livraisons, many=True).data)

    @action(detail=False, methods=["get"], url_path="recommandation")
    def recommandation(self, request):
        params = RecommandationParamsSerializer(data=request.query_params)
        params.is_valid(raise_exception=True)
        try:
            resultat = recommander_grossistes(**params.validated_data)
        except ZoneInconnue as exc:
            return Response({"zone": [str(exc)]}, status=status.HTTP_400_BAD_REQUEST)
        return Response(resultat)

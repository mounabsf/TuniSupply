from django.contrib.auth import get_user_model
from django.db.models import Count, F, Sum
from rest_framework import viewsets
from rest_framework.decorators import action, api_view, authentication_classes, permission_classes
from rest_framework.permissions import AllowAny
from rest_framework.response import Response

from .models import Commerce, DemandeAllocation, LigneDemande, Produit, StatutDemande
from .serializers import CommercePositionSerializer, CommerceSerializer, DemandeSerializer, ProduitSerializer
from rest_framework import status

from .services import regrouper_demandes_geographiquement
# TEMPORAIRE (développement) : pas d'authentification, en attendant le login du groupe.
OPEN = dict(authentication_classes=[], permission_classes=[AllowAny])


class DemandeViewSet(viewsets.ModelViewSet):
    serializer_class = DemandeSerializer
    authentication_classes = []
    permission_classes = [AllowAny]

    def get_queryset(self):
        qs = (DemandeAllocation.objects.select_related("commerce")
              .prefetch_related("lignes__produit").order_by("-pk"))
        statut = self.request.query_params.get("statut")
        return qs.filter(statut=statut) if statut else qs

    def perform_create(self, serializer):
        user = get_user_model().objects.filter(is_superuser=True).first()
        serializer.save(commercant=user)

    def update(self, request, *args, **kwargs):
        if not self.get_object().peut_modifier:
            return Response({"detail": "Seule une demande en attente peut être modifiée."}, status=400)
        return super().update(request, *args, **kwargs)

    @action(detail=True, methods=["post"])
    def statut(self, request, pk=None):
        demande = self.get_object()
        cibles = {"cloturer": StatutDemande.LIVREE, "annuler": StatutDemande.ANNULEE}
        act = request.data.get("action")
        if act not in cibles:
            return Response({"detail": "Action inconnue."}, status=400)
        if demande.est_terminee:
            return Response({"detail": "Demande déjà terminée."}, status=400)
        demande.statut = cibles[act]
        demande.save(update_fields=["statut"])
        return Response(self.get_serializer(demande).data)


class ProduitViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Produit.objects.all()
    serializer_class = ProduitSerializer
    authentication_classes = []
    permission_classes = [AllowAny]


class CommerceViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = Commerce.objects.select_related("zone")
    serializer_class = CommerceSerializer
    authentication_classes = []
    permission_classes = [AllowAny]

    @action(detail=True, methods=["patch"])
    def position(self, request, pk=None):
        """Enregistre la position GPS du commerce (utilisée par le regroupement)."""
        commerce = self.get_object()
        serializer = CommercePositionSerializer(commerce, data=request.data)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(self.get_serializer(commerce).data)


@api_view(["GET"])
@authentication_classes([])
@permission_classes([AllowAny])
def regroupement(request):
    try:
        rayon = float(request.query_params.get("rayon_km", 2))
        minimum = int(request.query_params.get("min_commerces", 3))
        return Response(regrouper_demandes_geographiquement(rayon_km=rayon, min_commerces=minimum))
    except (ValueError, TypeError) as erreur:
        message = str(erreur)
        if "could not convert" in message or "invalid literal" in message:
            message = "Paramètres invalides : rayon_km et min_commerces doivent être des nombres."
        return Response({"erreur": message}, status=status.HTTP_400_BAD_REQUEST)

from django.db import transaction
from rest_framework import serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied
from rest_framework.response import Response

from comptes.authentication import SessionAuthentication401
from comptes.models import Role, role_de

from .models import Stock, VenteStock
from .permissions import StockPermission
from .serializers import (
    StockSerializer,
    VenteStockSerializer,
    stocks_avec_couverture,
)
class StockViewSet(viewsets.ModelViewSet):
    serializer_class = StockSerializer
    authentication_classes = [SessionAuthentication401]
    permission_classes = [StockPermission]
    queryset = Stock.objects.select_related("commerce", "produit")

    def get_queryset(self):
        queryset = stocks_avec_couverture(super().get_queryset())
        role = role_de(self.request.user)
        if role == Role.COMMERCANT:
            queryset = queryset.filter(commerce__commercant=self.request.user)
        elif role not in (Role.ADMIN, Role.INSPECTEUR):
            return queryset.none()

        commerce = self.request.query_params.get("commerce")
        if commerce:
            try:
                commerce_id = serializers.IntegerField(min_value=1).run_validation(commerce)
            except serializers.ValidationError:
                raise serializers.ValidationError(
                    {"commerce": "Identifiant de commerce invalide."}
                )
            queryset = queryset.filter(commerce_id=commerce_id)
        return queryset

    @action(detail=True, methods=["post"])
    @transaction.atomic
    def vente(self, request, pk=None):
        stock = self.get_object()
        stock = Stock.objects.select_for_update().get(pk=stock.pk)
        serializer = VenteStockSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        quantite = serializer.validated_data["quantite"]
        if quantite > stock.quantite:
            raise serializers.ValidationError({
                "quantite": "La quantité vendue dépasse le stock disponible."
            })

        VenteStock.objects.create(stock=stock, quantite=quantite)
        stock.quantite -= quantite
        stock.save(update_fields=["quantite", "modifie_le"])
        return Response(
            {"detail": "Vente enregistrée; le stock a été mis à jour."},
            status=status.HTTP_201_CREATED,
        )

    def perform_create(self, serializer):
        commerce = serializer.validated_data["commerce"]
        if (
            role_de(self.request.user) == Role.COMMERCANT
            and commerce.commercant_id != self.request.user.pk
        ):
            raise PermissionDenied("Vous ne pouvez gérer que les stocks de vos commerces.")
        serializer.save()

    def perform_update(self, serializer):
        commerce = serializer.validated_data.get(
            "commerce", serializer.instance.commerce
        )
        if (
            role_de(self.request.user) == Role.COMMERCANT
            and commerce.commercant_id != self.request.user.pk
        ):
            raise PermissionDenied("Vous ne pouvez gérer que les stocks de vos commerces.")
        serializer.save()

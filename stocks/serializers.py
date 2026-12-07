from datetime import timedelta
from decimal import Decimal

from django.db.models import DecimalField, OuterRef, Subquery, Sum, Value
from django.db.models.functions import Coalesce
from django.utils import timezone
from rest_framework import serializers
from rest_framework.validators import UniqueTogetherValidator

from .models import Stock, VenteStock

PERIODE_VENTES_JOURS = 30


def stocks_avec_couverture(queryset):
    debut_periode = timezone.now() - timedelta(days=PERIODE_VENTES_JOURS)
    ventes = (
        VenteStock.objects.filter(
            stock_id=OuterRef("pk"),
            creee_le__gte=debut_periode,
        )
        .values("stock_id")
        .annotate(total=Sum("quantite"))
        .values("total")[:1]
    )
    decimal_field = DecimalField(max_digits=14, decimal_places=2)
    return queryset.annotate(
        ventes_30_jours=Coalesce(
            Subquery(ventes, output_field=decimal_field),
            Value(Decimal("0.00"), output_field=decimal_field),
            output_field=decimal_field,
        )
    )


class StockSerializer(serializers.ModelSerializer):
    commerce_nom = serializers.CharField(source="commerce.nom_boutique", read_only=True)
    produit_nom = serializers.CharField(source="produit.nom", read_only=True)
    est_critique = serializers.BooleanField(read_only=True)
    ventes_30_jours = serializers.SerializerMethodField()
    ventes_moyennes_journaliere = serializers.SerializerMethodField()
    jours_avant_epuisement = serializers.SerializerMethodField()

    class Meta:
        model = Stock
        fields = [
            "id",
            "commerce",
            "commerce_nom",
            "produit",
            "produit_nom",
            "quantite",
            "seuil_critique",
            "est_critique",
            "ventes_30_jours",
            "ventes_moyennes_journaliere",
            "jours_avant_epuisement",
            "cree_le",
            "modifie_le",
        ]
        read_only_fields = ["id", "cree_le", "modifie_le"]
        validators = [
            UniqueTogetherValidator(
                queryset=Stock.objects.all(),
                fields=("commerce", "produit"),
                message="Ce produit est déjà enregistré pour ce commerce.",
            )
        ]

    def get_ventes_moyennes_journaliere(self, obj):
        ventes = self.get_ventes_30_jours(obj)
        moyenne = ventes / PERIODE_VENTES_JOURS
        return moyenne.quantize(Decimal("0.0001"))

    def get_jours_avant_epuisement(self, obj):
        ventes = self.get_ventes_30_jours(obj)
        if ventes <= 0:
            return None
        moyenne = ventes / PERIODE_VENTES_JOURS
        jours = obj.quantite / moyenne
        return jours.quantize(Decimal("0.1"))

    def get_ventes_30_jours(self, obj):
        ventes = getattr(obj, "ventes_30_jours", None)
        if ventes is not None:
            return ventes
        debut_periode = timezone.now() - timedelta(days=PERIODE_VENTES_JOURS)
        return (
            VenteStock.objects.filter(stock=obj, creee_le__gte=debut_periode)
            .aggregate(total=Sum("quantite"))["total"]
            or Decimal("0")
        )


class VenteStockSerializer(serializers.ModelSerializer):
    class Meta:
        model = VenteStock
        fields = ["quantite"]

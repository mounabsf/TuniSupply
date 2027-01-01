from decimal import Decimal

from django.core.exceptions import ObjectDoesNotExist
from django.db.models import Sum
from django.utils import timezone
from rest_framework import serializers

from logistique.models import OperationRessource, StatutOperation
from .models import CentreDistribution, RessourceSubventionnee, SeuilStock


class CentreDistributionSerializer(serializers.ModelSerializer):
    class Meta:
        model = CentreDistribution
        fields = ["id", "nom", "adresse", "capacite_stockage"]


class SeuilStockSerializer(serializers.ModelSerializer):
    class Meta:
        model = SeuilStock
        fields = ["id", "type_ressource", "seuil_critique"]


class RessourceSubventionneeSerializer(serializers.ModelSerializer):
    # déclaré à la main pour avoir un message d'unicité clair en français
    id_lot = serializers.CharField(max_length=50)
    centre_nom = serializers.CharField(source="centre.nom", read_only=True)
    etat = serializers.CharField(read_only=True)
    etat_label = serializers.CharField(read_only=True)
    valeur_totale = serializers.DecimalField(max_digits=18, decimal_places=3, read_only=True)
    quantite_disponible = serializers.SerializerMethodField()
    fournisseur_nom = serializers.SerializerMethodField()

    class Meta:
        model = RessourceSubventionnee
        fields = ["id", "centre", "centre_nom", "id_lot", "type_ressource", "quantite_totale_lot",
                  "prix_achat_etat", "date_peremption", "conforme",
                  "etat", "etat_label", "valeur_totale", "quantite_disponible",
                  "fournisseur_nom"]

    def get_quantite_disponible(self, obj):
        reservee = getattr(obj, "quantite_reservee", Decimal("0"))
        return max(Decimal("0"), obj.quantite_totale_lot - reservee)

    def get_fournisseur_nom(self, obj):
        try:
            return obj.livraison.fournisseur.nom
        except ObjectDoesNotExist:
            return ""

    def validate_id_lot(self, valeur):
        valeur = valeur.strip()
        doublons = RessourceSubventionnee.objects.filter(id_lot=valeur)
        if self.instance is not None:
            doublons = doublons.exclude(pk=self.instance.pk)
        if doublons.exists():
            raise serializers.ValidationError("Ce numéro de lot existe déjà.")
        return valeur

    def validate(self, attrs):
        if self.instance is None:
            return attrs
        reservations = OperationRessource.objects.filter(
            ressource=self.instance,
            consommee=False,
            operation__statut_livraison__in=[
                StatutOperation.PLANIFIEE,
                StatutOperation.EN_COURS,
            ],
        )
        quantite_reservee = reservations.aggregate(total=Sum("quantite"))["total"] or Decimal("0")
        quantite = attrs.get("quantite_totale_lot", self.instance.quantite_totale_lot)
        conforme = attrs.get("conforme", self.instance.conforme)
        peremption = attrs.get("date_peremption", self.instance.date_peremption)
        if quantite < quantite_reservee:
            raise serializers.ValidationError({
                "quantite_totale_lot": (
                    f"Le stock ne peut pas être inférieur aux {quantite_reservee} unités réservées."
                )
            })
        if quantite_reservee and (not conforme or peremption < timezone.localdate()):
            raise serializers.ValidationError({
                "conforme": "Un lot réservé ne peut pas devenir non conforme ou périmé."
            })
        return attrs

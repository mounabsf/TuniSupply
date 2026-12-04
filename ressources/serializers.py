from rest_framework import serializers

from .analyse import normaliser
from .models import CentreDistribution, RessourceSubventionnee, SeuilStock


class CentreDistributionSerializer(serializers.ModelSerializer):
    class Meta:
        model = CentreDistribution
        fields = ["id", "nom", "adresse", "capacite_stockage"]


class RessourceSubventionneeSerializer(serializers.ModelSerializer):
    # déclaré à la main pour avoir un message d'unicité clair en français
    id_lot = serializers.CharField(max_length=50)
    centre_nom = serializers.CharField(source="centre.nom", read_only=True)
    etat = serializers.CharField(read_only=True)
    etat_label = serializers.CharField(read_only=True)
    valeur_totale = serializers.DecimalField(max_digits=18, decimal_places=3, read_only=True)

    class Meta:
        model = RessourceSubventionnee
        fields = ["id", "centre", "centre_nom", "id_lot", "type_ressource", "quantite_totale_lot",
                  "prix_achat_etat", "date_peremption", "conforme",
                  "etat", "etat_label", "valeur_totale"]

    def validate_id_lot(self, valeur):
        valeur = valeur.strip()
        doublons = RessourceSubventionnee.objects.filter(id_lot=valeur)
        if self.instance is not None:
            doublons = doublons.exclude(pk=self.instance.pk)
        if doublons.exists():
            raise serializers.ValidationError("Ce numéro de lot existe déjà.")
        return valeur


class SeuilStockSerializer(serializers.ModelSerializer):
    # déclaré à la main pour avoir un message d'unicité clair en français
    type_ressource = serializers.CharField(max_length=100)

    class Meta:
        model = SeuilStock
        fields = ["id", "type_ressource", "seuil_critique"]

    def validate_type_ressource(self, valeur):
        valeur = " ".join(valeur.split())
        if not valeur:
            raise serializers.ValidationError("Le type de ressource est obligatoire.")
        # « Farine » et « farine » sont le même type
        for autre in SeuilStock.objects.exclude(pk=getattr(self.instance, "pk", None)):
            if normaliser(autre.type_ressource) == normaliser(valeur):
                raise serializers.ValidationError("Un seuil existe déjà pour ce type de ressource.")
        return valeur
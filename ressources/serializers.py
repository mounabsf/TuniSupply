from rest_framework import serializers

from .models import CentreDistribution, RessourceSubventionnee, SeuilStock


class CentreDistributionSerializer(serializers.ModelSerializer):
    class Meta:
        model = CentreDistribution
        fields = ["id", "nom", "adresse", "capacite_stockage"]


class SeuilStockSerializer(serializers.ModelSerializer):
    class Meta:
        model = SeuilStock
        fields = ["id", "type_ressource", "seuil_critique"]

    def validate_type_ressource(self, value):
        value = " ".join(value.split())
        if not value:
            raise serializers.ValidationError("Le type de ressource est obligatoire.")
        return value

    def validate_seuil_critique(self, value):
        if value <= 0:
            raise serializers.ValidationError("Le seuil critique doit être supérieur à 0.")
        return value

    def validate(self, attrs):
        type_ressource = attrs.get("type_ressource")
        if type_ressource:
            normalized = " ".join(type_ressource.split()).casefold()
            seuils = SeuilStock.objects.all()
            if self.instance:
                seuils = seuils.exclude(pk=self.instance.pk)
            if any(" ".join(item.type_ressource.split()).casefold() == normalized for item in seuils):
                raise serializers.ValidationError({
                    "type_ressource": "Un seuil existe déjà pour ce type de ressource.",
                })
        return attrs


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
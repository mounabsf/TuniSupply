from django.db import transaction
from rest_framework import serializers
from .models import Avancee, Commerce, DemandeAllocation, LigneDemande, Produit
from .services import calculer_score
class ProduitSerializer(serializers.ModelSerializer):
    class Meta:
        model = Produit
        fields = ["id", "nom", "plafond_ministere"]


class CommerceSerializer(serializers.ModelSerializer):
    zone_nom = serializers.CharField(
        source="zone.nom",
        read_only=True
    )

    commercant_id = serializers.IntegerField(read_only=True)

    class Meta:
        model = Commerce
        fields = [
            "id",
            "nom_boutique",
            "zone",
            "zone_nom",
            "commercant_id",
            "adresse",
            "latitude",
            "longitude",
        ]

class CommercePositionSerializer(serializers.ModelSerializer):
    """Mise à jour de la position GPS d'un commerce (les deux champs sont obligatoires)."""

    latitude = serializers.DecimalField(max_digits=9, decimal_places=6,
                                        min_value=-90, max_value=90, coerce_to_string=False)
    longitude = serializers.DecimalField(max_digits=9, decimal_places=6,
                                         min_value=-180, max_value=180, coerce_to_string=False)

    class Meta:
        model = Commerce
        fields = ["latitude", "longitude"]

    def to_internal_value(self, data):
        # Le navigateur envoie souvent plus de 6 décimales : on arrondit.
        data = dict(data)
        for champ in ("latitude", "longitude"):
            try:
                data[champ] = round(float(data[champ]), 6)
            except (KeyError, TypeError, ValueError):
                pass
        return super().to_internal_value(data)


class LigneSerializer(serializers.ModelSerializer):
    produit_nom = serializers.CharField(source="produit.nom", read_only=True)

    class Meta:
        model = LigneDemande
        fields = ["id", "produit", "produit_nom", "quantite_demandee", "quantite_accordee"]
        read_only_fields = ["quantite_accordee"]


class DemandeSerializer(serializers.ModelSerializer):
    lignes = LigneSerializer(many=True, allow_empty=False)
    commerce_nom = serializers.CharField(source="commerce.nom_boutique", read_only=True)
    statut_label = serializers.CharField(source="get_statut_display", read_only=True)
    peut_modifier = serializers.BooleanField(read_only=True)
    est_terminee = serializers.BooleanField(read_only=True)

    class Meta:
        model = DemandeAllocation
        fields = ["id", "commerce", "commerce_nom", "date_demande", "statut", "statut_label",
                  "score_legitime", "peut_modifier", "est_terminee", "lignes"]
        read_only_fields = ["statut", "score_legitime", "date_demande"]

    def _save_lignes(self, demande, lignes):
        for l in lignes:
            LigneDemande.objects.create(demande=demande, **l)
        demande.score_legitime = calculer_score(demande)
        demande.save(update_fields=["score_legitime"])

    def create(self, validated_data):
        lignes = validated_data.pop("lignes")
        with transaction.atomic():
            demande = DemandeAllocation.objects.create(**validated_data)
            self._save_lignes(demande, lignes)
        return demande

    def update(self, instance, validated_data):
        lignes = validated_data.pop("lignes", None)
        with transaction.atomic():
            instance.commerce = validated_data.get("commerce", instance.commerce)
            instance.save()
            if lignes is not None:
                instance.lignes.all().delete()
                self._save_lignes(instance, lignes)
        return instance


class AvanceeMenuSerializer(serializers.ModelSerializer):
    class Meta:
        model = Avancee
        fields = ["id", "slug", "nom_menu", "icone", "statut"]


class AvanceeDetailSerializer(serializers.ModelSerializer):
    etapes = serializers.SerializerMethodField()

    class Meta:
        model = Avancee
        fields = ["id", "slug", "nom_menu", "titre", "icone", "objectif",
                  "description", "composant", "statut", "etapes"]

    def get_etapes(self, obj):
        return [e.texte for e in obj.etapes.all()]

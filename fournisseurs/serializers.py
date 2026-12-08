from decimal import Decimal

from django.utils import timezone
from rest_framework import serializers

from ressources.models import CentreDistribution, RessourceSubventionnee

from .models import Fournisseur, Livraison


class FournisseurSerializer(serializers.ModelSerializer):
    score_fiabilite = serializers.SerializerMethodField()

    class Meta:
        model = Fournisseur
        fields = [
            "id", "nom", "zone_couverte", "capacite_livraison", "statut",
            "score_fiabilite", "est_archive", "date_archivage", "date_creation",
        ]
        # Le statut et l'archivage passent par leurs propres endpoints.
        read_only_fields = ["statut", "est_archive", "date_archivage", "date_creation"]

    def validate_nom(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Le nom est obligatoire.")
        return value

    def validate_zone_couverte(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("La zone couverte est obligatoire.")
        return value

    def validate_capacite_livraison(self, value):
        if value <= 0:
            raise serializers.ValidationError("La capacité de livraison doit être supérieure à 0.")
        return value

    def get_score_fiabilite(self, obj):
        """Part des livraisons à la fois conformes et ponctuelles (en %), None sans historique."""
        total = obj.livraisons.count()
        if total == 0:
            return None
        bonnes = obj.livraisons.filter(conforme=True, ponctuel=True).count()
        return round(bonnes * 100 / total)


class StatutSerializer(serializers.Serializer):
    statut = serializers.ChoiceField(
        choices=[
            Fournisseur.Statut.ACTIF,
            Fournisseur.Statut.SUSPENDU,
            Fournisseur.Statut.SOUS_SURVEILLANCE,
        ]
    )


class RecommandationParamsSerializer(serializers.Serializer):
    zone = serializers.CharField()
    quantite = serializers.DecimalField(max_digits=12, decimal_places=2, min_value=Decimal("0.01"))
    limite = serializers.IntegerField(required=False, default=5, min_value=1, max_value=20)


class LivraisonSerializer(serializers.ModelSerializer):
    id_lot = serializers.SerializerMethodField()
    centre_nom = serializers.SerializerMethodField()
    type_ressource = serializers.SerializerMethodField()

    class Meta:
        model = Livraison
        fields = [
            "id", "date_prevue", "date_livraison", "quantite_livree",
            "conforme", "ponctuel", "id_lot", "centre_nom", "type_ressource",
        ]

    def get_id_lot(self, livraison):
        return livraison.ressource.id_lot if livraison.ressource_id else ""

    def get_centre_nom(self, livraison):
        return livraison.ressource.centre.nom if livraison.ressource_id else ""

    def get_type_ressource(self, livraison):
        return livraison.ressource.type_ressource if livraison.ressource_id else ""


class ReceptionLivraisonSerializer(serializers.Serializer):
    centre = serializers.PrimaryKeyRelatedField(queryset=CentreDistribution.objects.all())
    id_lot = serializers.CharField(max_length=50)
    type_ressource = serializers.CharField(max_length=100)
    quantite_livree = serializers.DecimalField(
        max_digits=12, decimal_places=2, min_value=Decimal("0.01")
    )
    prix_achat_etat = serializers.DecimalField(
        max_digits=10, decimal_places=3, min_value=Decimal("0")
    )
    date_peremption = serializers.DateField()
    date_prevue = serializers.DateField()
    date_livraison = serializers.DateField(default=timezone.localdate)
    conforme = serializers.BooleanField(default=True)

    def validate_id_lot(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Le numéro de lot est obligatoire.")
        if RessourceSubventionnee.objects.filter(id_lot=value).exists():
            raise serializers.ValidationError("Ce numéro de lot existe déjà.")
        return value

    def validate_type_ressource(self, value):
        value = value.strip()
        if not value:
            raise serializers.ValidationError("Le type de ressource est obligatoire.")
        return value

    def create(self, validated_data):
        fournisseur = validated_data.pop("fournisseur")
        centre = validated_data.pop("centre")
        id_lot = validated_data.pop("id_lot")
        type_ressource = validated_data.pop("type_ressource")
        quantite_livree = validated_data["quantite_livree"]
        conforme = validated_data["conforme"]
        ressource = RessourceSubventionnee.objects.create(
            centre=centre,
            id_lot=id_lot,
            type_ressource=type_ressource,
            quantite_totale_lot=quantite_livree,
            prix_achat_etat=validated_data["prix_achat_etat"],
            date_peremption=validated_data["date_peremption"],
            conforme=conforme,
        )
        return Livraison.objects.create(
            fournisseur=fournisseur,
            ressource=ressource,
            date_prevue=validated_data["date_prevue"],
            date_livraison=validated_data["date_livraison"],
            quantite_livree=quantite_livree,
            conforme=conforme,
            ponctuel=validated_data["date_livraison"] <= validated_data["date_prevue"],
        )

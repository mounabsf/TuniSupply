from math import ceil

from rest_framework import serializers
from rest_framework.validators import UniqueTogetherValidator
from django.db import transaction
from django.utils import timezone

from demandes.models import Produit

from .models import (
    InventairePhysique,
    LigneInventaire,
    MouvementStock,
    Stock,
    TypeMouvementStock,
)
from .services import calculer_jours_couverture


class StockSerializer(serializers.ModelSerializer):
    commerce_nom = serializers.CharField(source="commerce.nom_boutique", read_only=True)
    zone_nom = serializers.CharField(source="commerce.zone.nom", read_only=True)
    gouvernorat = serializers.CharField(
        source="commerce.zone.gouvernorat", read_only=True
    )
    produit_nom = serializers.CharField(source="produit.nom", read_only=True)
    est_critique = serializers.BooleanField(read_only=True)
    seuil_critique_effectif = serializers.IntegerField(read_only=True)
    seuil_alerte_produit = serializers.IntegerField(
        source="produit.seuil_alerte", read_only=True
    )
    produit_indisponible_national = serializers.BooleanField(
        source="produit.indisponible_national", read_only=True
    )
    produit_motif_rupture = serializers.CharField(
        source="produit.motif_rupture", read_only=True
    )
    sorties_30j = serializers.IntegerField(read_only=True)
    rythme_vente_moyen = serializers.SerializerMethodField()
    jours_avant_epuisement = serializers.SerializerMethodField()
    capacite_recommandee = serializers.SerializerMethodField()
    capacite_depassee = serializers.SerializerMethodField()

    class Meta:
        model = Stock
        fields = [
            "id",
            "commerce",
            "commerce_nom",
            "zone_nom",
            "gouvernorat",
            "produit",
            "produit_nom",
            "seuil_alerte_produit",
            "produit_indisponible_national",
            "produit_motif_rupture",
            "quantite",
            "seuil_critique",
            "seuil_critique_effectif",
            "est_critique",
            "sorties_30j",
            "rythme_vente_moyen",
            "jours_avant_epuisement",
            "capacite_max",
            "duree_rotation_cible_jours",
            "capacite_recommandee",
            "capacite_depassee",
            "actif",
            "cree_le",
            "modifie_le",
        ]
        read_only_fields = [
            "id",
            "actif",
            "cree_le",
            "modifie_le",
        ]
        validators = [
            UniqueTogetherValidator(
                queryset=Stock.objects.filter(actif=True),
                fields=("commerce", "produit"),
                message="Ce produit est déjà enregistré pour ce commerce.",
            )
        ]

    def get_rythme_vente_moyen(self, stock):
        sorties = getattr(stock, "sorties_30j", 0)
        return round(sorties / 30, 2) if sorties else None

    def get_jours_avant_epuisement(self, stock):
        return calculer_jours_couverture(
            stock.quantite, getattr(stock, "sorties_30j", 0)
        )

    def get_capacite_recommandee(self, stock):
        sorties = getattr(stock, "sorties_30j", 0)
        if not sorties:
            return None
        return ceil(sorties * stock.duree_rotation_cible_jours / 30)

    def get_capacite_depassee(self, stock):
        capacite_recommandee = self.get_capacite_recommandee(stock)
        return (
            (stock.capacite_max is not None and stock.quantite > stock.capacite_max)
            or (
                capacite_recommandee is not None
                and stock.quantite > capacite_recommandee
            )
        )


class MouvementStockSerializer(serializers.ModelSerializer):
    commerce_nom = serializers.CharField(
        source="commerce.nom_boutique", read_only=True
    )
    produit_nom = serializers.CharField(source="produit.nom", read_only=True)

    class Meta:
        model = MouvementStock
        fields = [
            "id",
            "stock",
            "commerce",
            "commerce_nom",
            "produit",
            "produit_nom",
            "type_mouvement",
            "quantite",
            "stock_avant",
            "stock_apres",
            "motif",
            "auteur",
            "cree_le",
        ]
        read_only_fields = [
            "id",
            "stock",
            "stock_avant",
            "stock_apres",
            "auteur",
            "cree_le",
        ]

    def validate(self, attrs):
        type_mouvement = attrs.get("type_mouvement")
        quantite = attrs.get("quantite")
        if type_mouvement == TypeMouvementStock.AJUSTEMENT:
            if quantite == 0:
                raise serializers.ValidationError(
                    {"quantite": "Un ajustement doit modifier le stock."}
                )
        elif quantite <= 0:
            raise serializers.ValidationError(
                {"quantite": "La quantité doit être supérieure à zéro."}
            )
        if type_mouvement in (
            TypeMouvementStock.TRANSFERT_ENTRANT,
            TypeMouvementStock.TRANSFERT_SORTANT,
        ):
            raise serializers.ValidationError(
                {"type_mouvement": "Ce type est réservé aux affectations."}
            )
        return attrs


class LigneInventaireSerializer(serializers.ModelSerializer):
    produit_nom = serializers.CharField(source="produit.nom", read_only=True)
    ecart = serializers.IntegerField(read_only=True)

    class Meta:
        model = LigneInventaire
        fields = [
            "id",
            "produit",
            "produit_nom",
            "quantite_theorique",
            "quantite_comptee",
            "ecart",
        ]
        read_only_fields = ["id", "quantite_theorique", "ecart"]


class InventairePhysiqueSerializer(serializers.ModelSerializer):
    lignes = LigneInventaireSerializer(many=True, allow_empty=False)
    commerce_nom = serializers.CharField(
        source="commerce.nom_boutique", read_only=True
    )

    class Meta:
        model = InventairePhysique
        fields = [
            "id",
            "commerce",
            "commerce_nom",
            "date_inventaire",
            "note",
            "lignes",
            "cree_le",
        ]
        read_only_fields = ["id", "cree_le"]
        extra_kwargs = {"lignes": {"allow_empty": False}}

    def validate(self, attrs):
        commerce = attrs.get("commerce")
        date_inventaire = attrs.get("date_inventaire", timezone.localdate())
        if InventairePhysique.objects.filter(
            commerce=commerce, date_inventaire=date_inventaire
        ).exists():
            raise serializers.ValidationError(
                {
                    "date_inventaire": (
                        "Un inventaire existe déjà pour ce commerce à cette date."
                    )
                }
            )
        return attrs

    def validate_lignes(self, lignes):
        produits = [ligne["produit"].pk for ligne in lignes]
        if len(produits) != len(set(produits)):
            raise serializers.ValidationError(
                "Un produit ne peut apparaître qu'une fois par inventaire."
            )
        return lignes

    def create(self, validated_data):
        lignes = validated_data.pop("lignes")
        demandeur = self.context["request"].user
        commerce = validated_data["commerce"]
        with transaction.atomic():
            stocks = {
                stock.produit_id: stock
                for stock in Stock.objects.select_for_update().filter(
                    commerce=commerce, actif=True
                )
            }
            produits_saisis = {ligne["produit"].pk for ligne in lignes}
            if produits_saisis != set(stocks):
                raise serializers.ValidationError(
                    {
                        "lignes": (
                            "L'inventaire doit contenir exactement tous les "
                            "produits actifs du commerce."
                        )
                    }
                )
            inventaire = InventairePhysique.objects.create(
                auteur=demandeur, **validated_data
            )
            for ligne in lignes:
                stock = stocks[ligne["produit"].pk]
                avant = stock.quantite
                compte = ligne["quantite_comptee"]
                LigneInventaire.objects.create(
                    inventaire=inventaire,
                    stock=stock,
                    produit=stock.produit,
                    quantite_theorique=avant,
                    quantite_comptee=compte,
                )
                ecart = compte - avant
                if ecart:
                    stock.quantite = compte
                    stock.save(update_fields=["quantite", "modifie_le"])
                    MouvementStock.objects.create(
                        stock=stock,
                        commerce=commerce,
                        produit=stock.produit,
                        type_mouvement="AJUSTEMENT",
                        quantite=ecart,
                        stock_avant=avant,
                        stock_apres=compte,
                        motif=f"Inventaire physique #{inventaire.pk}",
                        auteur=demandeur,
                    )
        return inventaire


class ParametresProduitStockSerializer(serializers.ModelSerializer):
    class Meta:
        model = Produit
        fields = [
            "id",
            "nom",
            "seuil_alerte",
            "indisponible_national",
            "motif_rupture",
            "rupture_modifiee_le",
        ]
        read_only_fields = ["id", "nom", "rupture_modifiee_le"]

    def validate(self, attrs):
        indisponible = attrs.get(
            "indisponible_national",
            getattr(self.instance, "indisponible_national", False),
        )
        motif = attrs.get("motif_rupture", getattr(self.instance, "motif_rupture", ""))
        if indisponible and not motif.strip():
            raise serializers.ValidationError(
                {"motif_rupture": "Indiquez le motif de la rupture nationale."}
            )
        return attrs

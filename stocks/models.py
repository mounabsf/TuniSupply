from django.core.validators import MinValueValidator
from django.db import models
from django.conf import settings
from django.utils import timezone

from demandes.models import Commerce, Produit


class Stock(models.Model):
    commerce = models.ForeignKey(
        Commerce, on_delete=models.CASCADE, related_name="stocks"
    )
    produit = models.ForeignKey(
        Produit, on_delete=models.PROTECT, related_name="stocks"
    )
    quantite = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(0)]
    )
    seuil_critique = models.PositiveIntegerField(
        default=0, validators=[MinValueValidator(0)]
    )
    capacite_max = models.PositiveIntegerField(
        null=True, blank=True, validators=[MinValueValidator(1)]
    )
    duree_rotation_cible_jours = models.PositiveIntegerField(
        default=30, validators=[MinValueValidator(1)]
    )
    actif = models.BooleanField(default=True)
    cree_le = models.DateTimeField(auto_now_add=True)
    modifie_le = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["produit__nom", "pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["commerce", "produit"],
                condition=models.Q(actif=True),
                name="unique_active_stock_per_commerce_product",
            )
        ]

    def __str__(self):
        return f"{self.produit} — {self.commerce} ({self.quantite})"

    @property
    def est_critique(self):
        return self.quantite <= self.seuil_critique_effectif

    @property
    def seuil_critique_effectif(self):
        return max(self.seuil_critique, self.produit.seuil_alerte)


class TypeMouvementStock(models.TextChoices):
    ENTREE = "ENTREE", "Entrée"
    VENTE = "VENTE", "Vente"
    SORTIE = "SORTIE", "Sortie"
    AJUSTEMENT = "AJUSTEMENT", "Ajustement"
    TRANSFERT_ENTRANT = "TRANSFERT_ENTRANT", "Transfert entrant"
    TRANSFERT_SORTANT = "TRANSFERT_SORTANT", "Transfert sortant"


class MouvementStock(models.Model):
    stock = models.ForeignKey(
        Stock, on_delete=models.SET_NULL, null=True, blank=True, related_name="mouvements"
    )
    commerce = models.ForeignKey(
        Commerce, on_delete=models.PROTECT, related_name="mouvements_stock"
    )
    produit = models.ForeignKey(
        Produit, on_delete=models.PROTECT, related_name="mouvements_stock"
    )
    type_mouvement = models.CharField(max_length=24, choices=TypeMouvementStock.choices)
    quantite = models.IntegerField()
    stock_avant = models.PositiveIntegerField()
    stock_apres = models.PositiveIntegerField()
    motif = models.CharField(max_length=240, blank=True)
    auteur = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="mouvements_stock",
    )
    cree_le = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-cree_le", "-pk"]


class InventairePhysique(models.Model):
    commerce = models.ForeignKey(
        Commerce, on_delete=models.PROTECT, related_name="inventaires_physiques"
    )
    date_inventaire = models.DateField(default=timezone.localdate)
    note = models.CharField(max_length=240, blank=True)
    auteur = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="inventaires_physiques",
    )
    cree_le = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-date_inventaire", "-pk"]
        constraints = [
            models.UniqueConstraint(
                fields=["commerce", "date_inventaire"],
                name="unique_daily_inventory_per_commerce",
            )
        ]


class LigneInventaire(models.Model):
    inventaire = models.ForeignKey(
        InventairePhysique, on_delete=models.CASCADE, related_name="lignes"
    )
    stock = models.ForeignKey(
        Stock, on_delete=models.SET_NULL, null=True, related_name="lignes_inventaire"
    )
    produit = models.ForeignKey(
        Produit, on_delete=models.PROTECT, related_name="lignes_inventaire"
    )
    quantite_theorique = models.PositiveIntegerField()
    quantite_comptee = models.PositiveIntegerField()

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["inventaire", "produit"],
                name="unique_product_per_daily_inventory",
            )
        ]

    @property
    def ecart(self):
        return self.quantite_comptee - self.quantite_theorique


class AffectationStock(models.Model):
    auteur = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        related_name="affectations_stock",
    )
    cree_le = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-cree_le", "-pk"]


class LigneAffectationStock(models.Model):
    affectation = models.ForeignKey(
        AffectationStock, on_delete=models.CASCADE, related_name="lignes"
    )
    demande_ligne = models.ForeignKey(
        "demandes.LigneDemande",
        on_delete=models.PROTECT,
        related_name="affectations_stock",
    )
    stock_source = models.ForeignKey(
        Stock, on_delete=models.SET_NULL, null=True, related_name="affectations_sortantes"
    )
    stock_destination = models.ForeignKey(
        Stock, on_delete=models.SET_NULL, null=True, related_name="affectations_entrantes"
    )
    quantite = models.PositiveIntegerField()
    jours_couverture_priorite = models.DecimalField(
        max_digits=10, decimal_places=1, null=True, blank=True
    )

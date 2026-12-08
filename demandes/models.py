from django.conf import settings
from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import models


# ---------- MODÈLES TEMPORAIRES (à remplacer par ceux des camarades) ----------
class ZoneGeographique(models.Model):
    """Zone administrative : gouvernorat et secteur (indépendante des groupes DBSCAN)."""
    nom = models.CharField(max_length=100)
    gouvernorat = models.CharField(max_length=100)

    def __str__(self):
        return f"{self.nom} ({self.gouvernorat})"


class Produit(models.Model):
    nom = models.CharField(max_length=100)
    prix_unitaire_legal = models.DecimalField(max_digits=10, decimal_places=3)
    # plafond officiel du ministère par demande (sert au calcul du score)
    plafond_ministere = models.DecimalField(max_digits=10, decimal_places=2, default=100)

    def __str__(self):
        return self.nom


class Commerce(models.Model):
    commercant = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                                   related_name="commerces")
    nom_boutique = models.CharField(max_length=150)
    matricule_fiscale = models.CharField(max_length=50, blank=True)
    adresse = models.CharField(max_length=255, blank=True)
    zone = models.ForeignKey(ZoneGeographique, on_delete=models.PROTECT)

    # Coordonnées GPS réelles du commerce (utilisées par DBSCAN)
    latitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True,
                                   validators=[MinValueValidator(-90), MaxValueValidator(90)])
    longitude = models.DecimalField(max_digits=9, decimal_places=6, null=True, blank=True,
                                    validators=[MinValueValidator(-180), MaxValueValidator(180)])

    def __str__(self):
        return self.nom_boutique


# ---------- TES MODÈLES ----------
class StatutDemande(models.TextChoices):
    EN_ATTENTE = "EN_ATTENTE", "En attente"
    ACCEPTEE = "ACCEPTEE", "Acceptée"
    REFUSEE = "REFUSEE", "Refusée"
    LIVREE = "LIVREE", "Livrée"
    ANNULEE = "ANNULEE", "Annulée"


class DemandeAllocation(models.Model):
    commercant = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE,
                                   related_name="demandes")                      # « emet »
    commerce = models.ForeignKey(Commerce, on_delete=models.PROTECT,
                                 related_name="demandes")
    grossiste = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL,
                                  null=True, blank=True, related_name="demandes_traitees")  # « traite »
    date_demande = models.DateTimeField(auto_now_add=True)
    date_acceptation = models.DateTimeField(null=True, blank=True)
    statut = models.CharField(max_length=20, choices=StatutDemande.choices,
                              default=StatutDemande.EN_ATTENTE)
    score_legitime = models.DecimalField(max_digits=5, decimal_places=2, default=0)

    class Meta:
        ordering = ["-date_demande"]

    def __str__(self):
        return f"Demande #{self.pk} - {self.commerce}"

    @property
    def peut_modifier(self):
        return self.statut == StatutDemande.EN_ATTENTE

    @property
    def est_terminee(self):
        return self.statut in (StatutDemande.LIVREE, StatutDemande.ANNULEE)


class LigneDemande(models.Model):
    demande = models.ForeignKey(DemandeAllocation, on_delete=models.CASCADE,
                                related_name="lignes")                           # composition « contient »
    produit = models.ForeignKey(Produit, on_delete=models.PROTECT)                # « concerne »
    quantite_demandee = models.DecimalField(max_digits=10, decimal_places=2)
    quantite_accordee = models.DecimalField(max_digits=10, decimal_places=2, default=0)

    def __str__(self):
        return f"{self.produit} x {self.quantite_demandee}"


# ---------- AVANCÉES (menu de gauche, lues depuis la base) ----------
class Avancee(models.Model):
    """Une fonctionnalité avancée du projet (affichée dans le menu de gauche)."""

    class Composant(models.TextChoices):
        GENERIQUE = "GENERIQUE", "Générique (texte seulement)"
        LEGITIMITE = "LEGITIMITE", "Simulateur de légitimité"
        REGROUPEMENT = "REGROUPEMENT", "Aperçu du regroupement"

    class Statut(models.TextChoices):
        ACTIVE = "ACTIVE", "Active"
        PROPOSEE = "PROPOSEE", "Proposée"

    slug = models.SlugField(unique=True)                 # sert dans l'URL
    nom_menu = models.CharField(max_length=60)           # texte du lien dans le menu
    titre = models.CharField(max_length=200)             # titre complet de la page
    icone = models.CharField(max_length=40, default="Sparkles")  # nom d'icône lucide-react
    objectif = models.TextField()
    description = models.TextField(blank=True)
    composant = models.CharField(max_length=20, choices=Composant.choices,
                                 default=Composant.GENERIQUE)
    statut = models.CharField(max_length=20, choices=Statut.choices, default=Statut.ACTIVE)
    visible_menu = models.BooleanField(default=True)
    ordre = models.PositiveIntegerField(default=0)

    class Meta:
        ordering = ["ordre", "id"]

    def __str__(self):
        return self.nom_menu


class EtapeAvancee(models.Model):
    avancee = models.ForeignKey(Avancee, on_delete=models.CASCADE, related_name="etapes")
    ordre = models.PositiveIntegerField(default=0)
    texte = models.CharField(max_length=300)

    class Meta:
        ordering = ["ordre", "id"]

    def __str__(self):
        return self.texte
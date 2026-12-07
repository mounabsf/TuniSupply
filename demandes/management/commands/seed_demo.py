"""
Données de démonstration pour le module Demandes / Regroupement géographique.

    python manage.py seed_demo

Ré-exécutable : un commerce n'est créé que s'il n'existe pas (par nom) ;
un historique n'est ajouté qu'aux commerces sans aucune demande ; une demande
en attente n'est ajoutée qu'aux commerces qui n'en ont plus.
Aucun compte utilisateur n'est créé : les commerces sont rattachés aux
commerçants existants.
"""
import random
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction
from django.utils import timezone

from demandes.models import (
    Commerce, DemandeAllocation, LigneDemande, Produit, StatutDemande, ZoneGeographique,
)
from demandes.services import calculer_score

# (zone, gouvernorat) -> commerces (nom, adresse, latitude, longitude)
# Les positions sont réelles (quartiers du Grand Tunis, Sousse, Sfax...).
COMMERCES = {
    ("Tunis Centre", "Tunis"): [
        ("Hanout El Baraka", "Avenue Habib Bourguiba", 36.799950, 10.186400),
        ("Epicerie Ennasr", "Rue de la Liberté", 36.810500, 10.177000),
        ("Hanout Admin", "Centre ville", 36.797800, 10.175500),
        ("Superette Bab Bhar", "Place de la Victoire", 36.799300, 10.180900),
        ("Epicerie Lafayette", "Rue de Marseille", 36.804600, 10.181300),
    ],
    ("Cité El Khadra", "Tunis"): [
        ("Hanout El Khadra", "Avenue de la Liberté, Cité El Khadra", 36.832600, 10.190200),
        ("Epicerie Essalem", "Rue 7020, Cité El Khadra", 36.835100, 10.193600),
        ("Alimentation Nour", "Rue Ibn Khaldoun, Cité El Khadra", 36.829800, 10.187400),
        ("Superette El Amal", "Rue 7106, Cité El Khadra", 36.837400, 10.188900),
    ],
    ("Ariana Ville", "Ariana"): [
        ("Epicerie Ariana Centre", "Avenue Habib Bourguiba, Ariana", 36.862500, 10.193300),
        ("Hanout Ennour", "Rue de Tunis, Ariana", 36.866100, 10.189900),
        ("Superette Menzah 6", "Avenue Othman Ibn Affen, Menzah 6", 36.857200, 10.181100),
    ],
    ("Ben Arous", "Ben Arous"): [
        ("Alimentation Ben Arous", "Avenue de France, Ben Arous", 36.753500, 10.227000),
        ("Epicerie El Yasmine", "Rue de la République, Ben Arous", 36.749800, 10.221800),
        ("Hanout Mourouj", "El Mourouj 3", 36.739600, 10.207400),
    ],
    ("Sousse Ville", "Sousse"): [
        ("Hanout Ali", "Rue de la République", 35.827000, 10.637500),
        ("Epicerie Boujaafar", "Avenue Hédi Chaker, Sousse", 35.831800, 10.640700),
        ("Superette Sahloul", "Route de Sahloul, Sousse", 35.837100, 10.596800),
    ],
    ("Sfax Sud", "Sfax"): [
        ("Alimentation Sara", "Route de Gabès km 3", 34.712000, 10.735000),
    ],
    ("Nabeul Centre", "Nabeul"): [
        ("Superette Karim", "Avenue de l'Indépendance", 36.453000, 10.735500),
    ],
    ("Bizerte Nord", "Bizerte"): [
        ("Epicerie du Port", "Rue du Port", 37.273500, 9.874000),
    ],
}

# Paniers types : (produit, quantité de base). Les quantités varient un peu.
PANIERS = [
    [("Sucre", 60), ("Farine", 40)],
    [("Huile", 30), ("Semoule", 50)],
    [("Lait", 120), ("Sucre", 40)],
    [("Riz", 50), ("Pâtes", 90)],
    [("Farine", 70), ("Semoule", 45), ("Huile", 20)],
    [("Huile d'olive 1L", 35), ("Sucre", 55)],
    [("Lait", 150), ("Pâtes", 60)],
    [("Sucre", 160)],            # dépasse le plafond : score de légitimité bas
    [("Riz", 110), ("Huile", 25)],  # riz au-dessus du plafond (80)
]

# Commerces volontairement sans demande en attente (historique seulement).
SANS_ATTENTE = {"Superette Menzah 6"}

PRODUITS_MANQUANTS = {"Pâtes": ("1.200", 150), "Huile d'olive 1L": ("15.000", 100)}


class Command(BaseCommand):
    help = "Ajoute des commerces localisés et des demandes de démonstration."

    def add_arguments(self, parser):
        parser.add_argument("--graine", type=int, default=2026,
                            help="Graine aléatoire (mêmes données à chaque exécution).")

    @transaction.atomic
    def handle(self, *args, graine, **options):
        rnd = random.Random(graine)
        User = get_user_model()

        commercants = list(
            User.objects.filter(profil__role="COMMERCANT", is_active=True).order_by("pk")
        ) or list(User.objects.filter(is_superuser=True).order_by("pk")[:1])
        if not commercants:
            raise CommandError("Aucun commerçant ni administrateur : créez d'abord un compte.")

        produits = {p.nom: p for p in Produit.objects.all()}
        for nom, (prix, plafond) in PRODUITS_MANQUANTS.items():
            if nom not in produits:
                produits[nom] = Produit.objects.create(
                    nom=nom, prix_unitaire_legal=Decimal(prix), plafond_ministere=plafond)

        nb_commerces = nb_demandes = 0
        tous = []
        i = 0
        for (zone_nom, gouvernorat), liste in COMMERCES.items():
            zone, _ = ZoneGeographique.objects.get_or_create(nom=zone_nom, defaults={"gouvernorat": gouvernorat})
            for nom, adresse, lat, lng in liste:
                commerce = Commerce.objects.filter(nom_boutique=nom).first()
                if commerce is None:
                    commerce = Commerce.objects.create(
                        nom_boutique=nom, adresse=adresse, zone=zone,
                        commercant=commercants[i % len(commercants)],
                        matricule_fiscale=f"{1200000 + i * 137}/A/M/000",
                        latitude=lat, longitude=lng,
                    )
                    nb_commerces += 1
                elif commerce.latitude is None or commerce.longitude is None:
                    commerce.latitude, commerce.longitude = lat, lng
                    commerce.save(update_fields=["latitude", "longitude"])
                tous.append(commerce)
                i += 1

        maintenant = timezone.now()
        for commerce in tous:
            statuts = []
            # 1 ou 2 demandes en attente : ce sont elles qui alimentent le regroupement.
            en_attente = commerce.demandes.filter(statut=StatutDemande.EN_ATTENTE).exists()
            if not en_attente and commerce.nom_boutique not in SANS_ATTENTE:
                statuts += [StatutDemande.EN_ATTENTE] * rnd.choice([1, 1, 2])
            # Historique (statistiques) seulement pour un commerce tout neuf.
            if not commerce.demandes.exists():
                statuts += rnd.sample(
                    [StatutDemande.LIVREE, StatutDemande.LIVREE, StatutDemande.ACCEPTEE,
                     StatutDemande.REFUSEE, StatutDemande.ANNULEE],
                    k=rnd.choice([1, 2]),
                )

            for statut in statuts:
                demande = DemandeAllocation.objects.create(
                    commercant=commerce.commercant, commerce=commerce, statut=statut)
                # date passée réaliste (auto_now_add impose "maintenant" à la création)
                jours = rnd.randint(0, 3) if statut == StatutDemande.EN_ATTENTE else rnd.randint(4, 60)
                DemandeAllocation.objects.filter(pk=demande.pk).update(
                    date_demande=maintenant - timedelta(days=jours, hours=rnd.randint(0, 20)))

                for nom_produit, base in rnd.choice(PANIERS):
                    quantite = Decimal(max(1, round(base * rnd.uniform(0.7, 1.3))))
                    accordee = quantite if statut in (StatutDemande.LIVREE, StatutDemande.ACCEPTEE) else 0
                    LigneDemande.objects.create(
                        demande=demande, produit=produits[nom_produit],
                        quantite_demandee=quantite, quantite_accordee=accordee)

                demande.score_legitime = calculer_score(demande)
                demande.save(update_fields=["score_legitime"])
                nb_demandes += 1

        self.stdout.write(self.style.SUCCESS(
            f"{nb_commerces} commerce(s) et {nb_demandes} demande(s) ajoutés."))

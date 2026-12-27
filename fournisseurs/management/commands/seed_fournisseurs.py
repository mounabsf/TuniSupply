from datetime import date, timedelta
from decimal import Decimal

from django.core.management.base import BaseCommand

from fournisseurs.models import Fournisseur, Livraison

# Les 3 fournisseurs d'origine (inchangés) : leurs livraisons sont générées par formule, comme avant.
DONNEES_INITIALES = [
    ("Grossiste Sfax Distribution", "Sfax", "5000", "ACTIF"),
    ("Centrale du Sahel", "Sousse, Monastir", "3200", "SOUS_SURVEILLANCE"),
    ("Tunis Approvisionnement", "Grand Tunis", "8000", "SUSPENDU"),
]

# Fournisseurs fictifs ajoutés pour la démonstration : le suffixe « (démo) » les identifie
# (le modèle n'a pas de champ « démo »). Livraisons : (jours avant aujourd'hui, quantité, conforme, ponctuel).
DONNEES_DEMO = [
    ("Bizerte Négoce Alimentaire (démo)", "Bizerte", "2500", "ACTIF",
     [(7, 300, True, True), (14, 280, True, True), (21, 320, True, False), (28, 300, True, True), (35, 260, True, True)]),
    ("Comptoir du Cap Bon (démo)", "Nabeul", "3800", "ACTIF",
     [(7, 400, True, True), (14, 420, True, True), (21, 380, False, True), (28, 400, True, True), (35, 410, True, True)]),
    ("Kairouan Denrées (démo)", "Kairouan", "1800", "INACTIF",
     [(60, 150, True, False), (75, 160, False, False), (90, 140, True, True)]),
    ("Gabès Logistique Vivres (démo)", "Gabès, Médenine", "2900", "SOUS_SURVEILLANCE",
     [(7, 220, False, False), (14, 250, True, False), (21, 230, True, True), (28, 240, False, False), (35, 260, True, True)]),
    ("Nord-Ouest Approvisionnement (démo)", "Jendouba, Le Kef", "4200", "ACTIF",
     [(7, 500, True, True), (14, 480, True, True), (21, 520, True, True), (28, 510, True, True), (35, 490, True, True)]),
]


class Command(BaseCommand):
    help = ("Ajoute les fournisseurs et livraisons de démonstration manquants (idempotent : un fournisseur "
            "déjà présent, même nom, n'est jamais modifié et ne reçoit aucune livraison).")

    def _creer(self, nom, zone, capacite, statut, livraisons):
        """Crée le fournisseur s'il n'existe pas (nom insensible à la casse). Renvoie True si créé."""
        if Fournisseur.objects.filter(nom__iexact=nom).exists():
            return False
        f = Fournisseur.objects.create(nom=nom, zone_couverte=zone, capacite_livraison=Decimal(capacite),
                                       statut=statut)
        for jours, quantite, conforme, ponctuel in livraisons:
            jour = date.today() - timedelta(days=jours)
            if not Livraison.objects.filter(fournisseur=f, date_livraison=jour, quantite_livree=quantite).exists():
                Livraison.objects.create(fournisseur=f, date_livraison=jour, quantite_livree=Decimal(quantite),
                                         conforme=conforme, ponctuel=ponctuel)
        return True

    def handle(self, *args, **options):
        crees = 0
        for i, (nom, zone, capacite, statut) in enumerate(DONNEES_INITIALES):
            livraisons = [(7 * (j + 1), 200 + 50 * j, (j + i) % 4 != 0, (j + i) % 3 != 0) for j in range(5)]
            crees += self._creer(nom, zone, capacite, statut, livraisons)
        for nom, zone, capacite, statut, livraisons in DONNEES_DEMO:
            crees += self._creer(nom, zone, capacite, statut, livraisons)
        total = len(DONNEES_INITIALES) + len(DONNEES_DEMO)
        self.stdout.write(self.style.SUCCESS(
            f"{crees} fournisseur(s) créé(s), {total - crees} déjà présent(s) laissé(s) intact(s)."))

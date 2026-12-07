from datetime import timedelta

from django.core.management.base import BaseCommand
from django.utils import timezone

from ressources.models import CentreDistribution, RessourceSubventionnee, SeuilStock


class Command(BaseCommand):
    help = ("Crée des centres, lots et seuils de démonstration pour le module Ressources "
            "(avec de quoi déclencher des alertes de pénurie et des incohérences de volume).")

    def handle(self, *args, **options):
        aujourdhui = timezone.localdate()

        centres = {}
        for nom, adresse, capacite in [
            ("Dépôt de Tunis", "Zone industrielle Charguia, Tunis", 50000),
            ("Dépôt de Sfax", "Route de Gabès, Sfax", 40000),
            ("Dépôt de Sousse", "Zone industrielle Sidi Abdelhamid, Sousse", 30000),
            ("Dépôt de Gabès", "Zone industrielle Ghannouch, Gabès", 6000),
        ]:
            centres[nom], _ = CentreDistribution.objects.get_or_create(
                nom=nom, defaults={"adresse": adresse, "capacite_stockage": capacite})

        # (centre, numéro de lot, type, quantité, prix, jours avant péremption, conforme)
        lots = [
            ("Dépôt de Tunis", "TUN-F-001", "Farine", 5000, "0.500", 120, True),
            ("Dépôt de Tunis", "TUN-H-001", "Huile végétale", 1200, "2.600", -5, True),     # périmé
            ("Dépôt de Tunis", "TUN-H-002", "Huile végétale", 700, "2.600", 200, True),
            ("Dépôt de Tunis", "TUN-L-001", "Lait", 900, "1.300", 12, True),                # expire bientôt
            ("Dépôt de Tunis", "TUN-L-002", "Lait", 1600, "1.300", 150, True),
            ("Dépôt de Sfax", "SFX-S-001", "Semoule", 3000, "0.700", 90, True),
            ("Dépôt de Sfax", "SFX-U-001", "Sucre", 800, "1.200", 200, False),              # non conforme
            ("Dépôt de Sfax", "SFX-F-001", "Farine", 4000, "0.500", 45, True),
            ("Dépôt de Sfax", "SFX-F-002", "Farine", 38000, "0.500", 150, True),            # volume aberrant
            ("Dépôt de Sousse", "SOU-F-001", "Farine", 2500, "0.500", 60, True),
            ("Dépôt de Sousse", "SOU-F-002", "Farine", 2500, "0.500", 60, True),            # doublon probable
            ("Dépôt de Sousse", "SOU-H-001", "Huile végétale", 1800, "2.600", 150, False),  # non conforme
            ("Dépôt de Gabès", "GAB-F-001", "Farine", 3200, "0.500", 80, True),
            ("Dépôt de Gabès", "GAB-S-001", "Semoule", 4300, "0.700", 100, True),           # centre plein
        ]
        for centre, id_lot, type_ressource, quantite, prix, jours, conforme in lots:
            RessourceSubventionnee.objects.get_or_create(
                id_lot=id_lot,
                defaults={
                    "centre": centres[centre],
                    "type_ressource": type_ressource,
                    "quantite_totale_lot": quantite,
                    "prix_achat_etat": prix,
                    "date_peremption": aujourdhui + timedelta(days=jours),
                    "conforme": conforme,
                },
            )

        for type_ressource, seuil in [("Farine", 15000), ("Semoule", 5000), ("Huile végétale", 1000),
                                      ("Sucre", 1000), ("Lait", 2000)]:
            SeuilStock.objects.get_or_create(type_ressource=type_ressource,
                                             defaults={"seuil_critique": seuil})

        self.stdout.write(self.style.SUCCESS("Données de démonstration chargées."))
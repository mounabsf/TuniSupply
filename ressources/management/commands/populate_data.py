from django.core.management.base import BaseCommand
from ressources.models import CentreDistribution, RessourceSubventionnee

class Command(BaseCommand):
    help = 'Populate the database with sample data for testing purposes.'

    def handle(self, *args, **kwargs):
        # Create sample centres
        centres = [
            CentreDistribution(nom='Centre A', adresse='123 Rue A', capacite_stockage=1000),
            CentreDistribution(nom='Centre B', adresse='456 Rue B', capacite_stockage=1500),
            CentreDistribution(nom='Centre C', adresse='789 Rue C', capacite_stockage=2000),
        ]
        CentreDistribution.objects.bulk_create(centres)

        # Create sample resources
        ressources = [
            RessourceSubventionnee(
                id_lot='LOT001', type_ressource='Riz', centre=centres[0],
                quantite_totale_lot=500, prix_achat_etat=1.5, date_peremption='2026-12-31', conforme=True
            ),
            RessourceSubventionnee(
                id_lot='LOT002', type_ressource='Farine', centre=centres[1],
                quantite_totale_lot=300, prix_achat_etat=0.8, date_peremption='2026-11-30', conforme=True
            ),
            RessourceSubventionnee(
                id_lot='LOT003', type_ressource='Huile', centre=centres[2],
                quantite_totale_lot=700, prix_achat_etat=2.0, date_peremption='2027-01-15', conforme=False
            ),
        ]
        RessourceSubventionnee.objects.bulk_create(ressources)

        self.stdout.write(self.style.SUCCESS('Successfully populated the database with sample data.'))
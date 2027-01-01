from django.core.management.base import BaseCommand

from inventory.models import Product, StockMovement


PRODUCTS = [
    ("HUILE-001", "Huile végétale", "Épicerie", "8.50", 42, 20),
    ("SEMOULE-001", "Semoule fine", "Céréales", "1.80", 95, 30),
    ("SUCRE-001", "Sucre blanc", "Épicerie", "2.40", 18, 25),
    ("FARINE-001", "Farine", "Céréales", "1.60", 64, 20),
    ("LAIT-001", "Lait demi-écrémé", "Produits frais", "1.35", 0, 15),
]


class Command(BaseCommand):
    help = "Charge un catalogue de stock de démonstration sans écraser les produits existants."

    def handle(self, *args, **options):
        created = 0
        for sku, name, category, price, quantity, minimum_stock in PRODUCTS:
            product, was_created = Product.objects.get_or_create(
                sku=sku,
                defaults={
                    "name": name,
                    "category": category,
                    "unit_price": price,
                    "quantity": quantity,
                    "minimum_stock": minimum_stock,
                    "description": "Produit de démonstration TuniSupply.",
                },
            )
            if was_created:
                created += 1
                if quantity:
                    StockMovement.objects.create(
                        product=product,
                        movement_type=StockMovement.MovementType.IN,
                        quantity=quantity,
                        stock_before=0,
                        stock_after=quantity,
                        reason="Stock initial de démonstration",
                    )

        self.stdout.write(self.style.SUCCESS(f"Catalogue de démonstration chargé ({created} nouveaux produits)."))

from django.core.management.base import BaseCommand

from logistique.batching import planifier_demandes_acceptees


class Command(BaseCommand):
    help = "Create planned delivery operations for accepted requests ready to be batched."

    def handle(self, *args, **options):
        operations = planifier_demandes_acceptees()
        if not operations:
            self.stdout.write("No delivery batches were ready.")
            return

        for operation in operations:
            self.stdout.write(
                self.style.SUCCESS(
                    f"Created operation {operation.pk} with "
                    f"{operation.demandes.count()} accepted request(s)."
                )
            )

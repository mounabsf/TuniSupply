from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("demandes", "0004_demandeallocation_date_acceptation"),
        ("logistique", "0004_operationlogistique_ordre_planifie"),
    ]

    operations = [
        migrations.AddField(
            model_name="operationlogistique",
            name="demandes",
            field=models.ManyToManyField(
                blank=True,
                related_name="operations_logistiques",
                to="demandes.demandeallocation",
            ),
        ),
    ]

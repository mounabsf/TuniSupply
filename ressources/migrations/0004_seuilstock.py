# Generated manually to restore stock-threshold support.

import django.core.validators
from decimal import Decimal
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("ressources", "0003_delete_seuilstock"),
    ]

    operations = [
        migrations.CreateModel(
            name="SeuilStock",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("type_ressource", models.CharField(max_length=100, unique=True, verbose_name="type de ressource")),
                ("seuil_critique", models.DecimalField(decimal_places=2, max_digits=12, validators=[django.core.validators.MinValueValidator(Decimal("0.01"))], verbose_name="seuil critique")),
            ],
            options={
                "verbose_name": "seuil de pénurie",
                "verbose_name_plural": "seuils de pénurie",
                "ordering": ["type_ressource"],
            },
        ),
    ]

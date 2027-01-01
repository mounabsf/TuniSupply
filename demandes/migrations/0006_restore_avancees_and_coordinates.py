from django.core.validators import MaxValueValidator, MinValueValidator
from django.db import migrations, models
import django.db.models.deletion


class Migration(migrations.Migration):
    dependencies = [
        ("demandes", "0005_remove_etapeavancee_avancee_remove_commerce_latitude_and_more"),
    ]

    operations = [
        migrations.AddField(
            model_name="commerce",
            name="latitude",
            field=models.DecimalField(
                blank=True,
                decimal_places=6,
                max_digits=9,
                null=True,
                validators=[MinValueValidator(-90), MaxValueValidator(90)],
            ),
        ),
        migrations.AddField(
            model_name="commerce",
            name="longitude",
            field=models.DecimalField(
                blank=True,
                decimal_places=6,
                max_digits=9,
                null=True,
                validators=[MinValueValidator(-180), MaxValueValidator(180)],
            ),
        ),
        migrations.CreateModel(
            name="Avancee",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("slug", models.SlugField(unique=True)),
                ("nom_menu", models.CharField(max_length=60)),
                ("titre", models.CharField(max_length=200)),
                ("icone", models.CharField(default="Sparkles", max_length=40)),
                ("objectif", models.TextField()),
                ("description", models.TextField(blank=True)),
                ("composant", models.CharField(
                    choices=[
                        ("GENERIQUE", "Générique (texte seulement)"),
                        ("LEGITIMITE", "Simulateur de légitimité"),
                        ("REGROUPEMENT", "Aperçu du regroupement"),
                    ],
                    default="GENERIQUE",
                    max_length=20,
                )),
                ("statut", models.CharField(
                    choices=[("ACTIVE", "Active"), ("PROPOSEE", "Proposée")],
                    default="ACTIVE",
                    max_length=20,
                )),
                ("visible_menu", models.BooleanField(default=True)),
                ("ordre", models.PositiveIntegerField(default=0)),
            ],
            options={"ordering": ["ordre", "id"]},
        ),
        migrations.CreateModel(
            name="EtapeAvancee",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("ordre", models.PositiveIntegerField(default=0)),
                ("texte", models.CharField(max_length=300)),
                ("avancee", models.ForeignKey(
                    on_delete=django.db.models.deletion.CASCADE,
                    related_name="etapes",
                    to="demandes.avancee",
                )),
            ],
            options={"ordering": ["ordre", "id"]},
        ),
    ]

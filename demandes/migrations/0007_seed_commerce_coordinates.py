from django.db import migrations


COORDONNEES_PAR_BOUTIQUE = {
    # Approximate demo coordinates for the local seed data.
    "Hanout El Baraka": (36.8065, 10.1815),
    "Epicerie Ennasr": (36.7510, 10.2320),
    "Hanout Ali": (35.8256, 10.6369),
    "Alimentation Sara": (34.7400, 10.7600),
    "Superette Karim": (36.4510, 10.7350),
    "Epicerie du Port": (37.2746, 9.8739),
    "Epicerie El Wafa": (36.8080, 10.1830),
    "Hanout Bab Souika": (36.8125, 10.1705),
    "Epicerie El Medina": (36.8005, 10.1715),
    "Epicerie El Amal": (37.2755, 9.8750),
}


def seed_coordinates(apps, schema_editor):
    Commerce = apps.get_model("demandes", "Commerce")
    for nom_boutique, (latitude, longitude) in COORDONNEES_PAR_BOUTIQUE.items():
        Commerce.objects.filter(nom_boutique=nom_boutique).update(
            latitude=latitude,
            longitude=longitude,
        )


class Migration(migrations.Migration):
    dependencies = [
        ("demandes", "0006_restore_avancees_and_coordinates"),
    ]

    operations = [
        migrations.RunPython(seed_coordinates, migrations.RunPython.noop),
    ]

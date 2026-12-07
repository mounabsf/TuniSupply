from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("demandes", "0003_commerce_latitude_commerce_longitude"),
    ]

    operations = [
        migrations.AddField(
            model_name="demandeallocation",
            name="date_acceptation",
            field=models.DateTimeField(blank=True, null=True),
        ),
    ]

from django.contrib import admin
from .models import CentreDistribution, RessourceSubventionnee, SeuilStock


@admin.register(CentreDistribution)
class CentreDistributionAdmin(admin.ModelAdmin):
    list_display = ("nom", "adresse", "capacite_stockage")
    search_fields = ("nom",)


@admin.register(RessourceSubventionnee)
class RessourceSubventionneeAdmin(admin.ModelAdmin):
    list_display = ("id_lot", "type_ressource", "centre", "quantite_totale_lot",
                    "prix_achat_etat", "date_peremption", "conforme")
    list_filter = ("centre", "conforme")
    search_fields = ("id_lot", "type_ressource")


@admin.register(SeuilStock)
class SeuilStockAdmin(admin.ModelAdmin):
    list_display = ("type_ressource", "seuil_critique")
    search_fields = ("type_ressource",)
from django.contrib import admin
from .models import (ZoneGeographique, Produit, Commerce,
                     DemandeAllocation, LigneDemande,Avancee, EtapeAvancee)


class LigneInline(admin.TabularInline):
    model = LigneDemande
    extra = 1

class EtapeInline(admin.TabularInline):
    model = EtapeAvancee
    extra = 1

@admin.register(Avancee)
class AvanceeAdmin(admin.ModelAdmin):
    list_display = ("nom_menu", "statut", "visible_menu", "ordre")
    list_editable = ("statut", "visible_menu", "ordre")
    prepopulated_fields = {"slug": ("nom_menu",)}
    inlines = [EtapeInline]

@admin.register(DemandeAllocation)
class DemandeAdmin(admin.ModelAdmin):
    list_display = ("id", "commerce", "commercant", "statut", "score_legitime", "date_demande")
    list_filter = ("statut",)
    inlines = [LigneInline]


admin.site.register(ZoneGeographique)
admin.site.register(Produit)
admin.site.register(Commerce)
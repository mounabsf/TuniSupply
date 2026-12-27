"""Section « intelligence » (Carte & Intelligence IA) du tableau de bord.

Tout vient de données réelles : positions GPS des commerces, groupes DBSCAN calculés à l'instant
sur les demandes en attente (ils ne sont pas enregistrés : aucun « historique de regroupements »
n'existe) et analyses Gemini enregistrées. Aucun appel à Gemini n'est fait ici.
"""
import logging

from django.db.models import Count

from comptes.models import Role
from dashboard.registry import enregistrer
from demandes import services as demandes_services
from demandes.models import Commerce, StatutDemande, DemandeAllocation, ZoneGeographique

from . import indicateurs, permissions
from .models import AnalyseIA, Niveau, TypeAnalyse

logger = logging.getLogger("ia")
COULEUR_NIVEAU = {"FAIBLE": "#5f6a26", "MOYEN": "#e8b44a", "ELEVE": "#d2642f", "CRITIQUE": "#c4442b"}


@enregistrer("intelligence", titre="Carte & Intelligence IA", ordre=70,
             description="Géolocalisation, regroupements et analyses assistées par Gemini")
def stats_intelligence(ctx):
    if ctx.role not in permissions.PENURIE:     # le commerçant n'a pas accès aux analyses
        return {}
    commerces = Commerce.objects.all()
    total = commerces.count()
    geolocalises = commerces.exclude(latitude__isnull=True).exclude(longitude__isnull=True).count()
    zones = ZoneGeographique.objects.count()
    gouvernorats = ZoneGeographique.objects.values("gouvernorat").distinct().count()

    kpis = [
        {"label": "Commerces géolocalisés", "valeur": geolocalises, "detail": f"sur {total} commerce(s)"},
        {"label": "Zones géographiques", "valeur": zones, "detail": f"dans {gouvernorats} gouvernorat(s)"},
    ]
    try:  # groupes DBSCAN actuels (rayon 2 km, 3 commerces minimum) : calcul en lecture seule
        r = demandes_services.regrouper_demandes_geographiquement()
        kpis.append({"label": "Groupes géographiques", "valeur": r["nombre_groupes"],
                     "detail": f"{r['nombre_isoles']} commerce(s) isolé(s) · demandes en attente"})
    except Exception:
        logger.exception("Regroupement indisponible pour le tableau de bord")

    # niveau de risque des demandes en attente (règles chiffrées, sans IA)
    demandes = list(DemandeAllocation.objects.filter(statut=StatutDemande.EN_ATTENTE)
                    .select_related("commerce__zone").prefetch_related("lignes__produit"))
    niveaux = dict.fromkeys(Niveau.values, 0)
    try:
        for ev in indicateurs.evaluer_demandes(demandes).values():
            niveaux[ev["niveau_regles"]] += 1
    except Exception:
        logger.exception("Évaluation des demandes indisponible pour le tableau de bord")
    a_risque = sum(n for niv, n in niveaux.items() if niv != "FAIBLE")
    kpis.append({"label": "Demandes à risque", "valeur": a_risque,
                 "detail": f"sur {len(demandes)} en attente (règles chiffrées)"})

    analyses = AnalyseIA.objects.all()
    derniere = analyses.first()
    kpis.append({"label": "Analyses Gemini", "valeur": analyses.count(),
                 "detail": (f"dernière : {derniere.get_type_analyse_display().lower()}, "
                            f"{derniere.cree_le.astimezone().strftime('%d/%m/%Y %H:%M')}")
                 if derniere else "aucune analyse enregistrée"})
    return {
        "kpis": kpis,
        "graphiques": [
            {"type": "anneau", "titre": "Risque des demandes en attente", "centre": "demandes",
             "items": [{"label": dict(Niveau.choices)[n], "value": v, "color": COULEUR_NIVEAU[n]}
                       for n, v in niveaux.items() if v]},
            {"type": "barres", "titre": "Analyses IA par type",
             "items": [{"label": dict(TypeAnalyse.choices)[r["type_analyse"]], "value": r["n"]}
                       for r in analyses.values("type_analyse").annotate(n=Count("id")).order_by("-n")]},
        ],
    }

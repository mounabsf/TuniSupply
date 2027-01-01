"""Section « fournisseurs » du tableau de bord (carte de la page d'accueil).

Uniquement des comptages réels : aucun chiffre n'est supposé. Le modèle n'a pas de catégorie de
produit : la répartition se fait donc par statut et par zone couverte, qui existent réellement.
"""
from django.db.models import Count, Sum

from dashboard.registry import enregistrer

from .models import Fournisseur, Livraison

COULEUR_STATUT = {  # palette du projet (frontend/src/couleurs.js)
    Fournisseur.Statut.ACTIF: "#5f6a26", Fournisseur.Statut.SOUS_SURVEILLANCE: "#e8b44a",
    Fournisseur.Statut.SUSPENDU: "#c4442b", Fournisseur.Statut.INACTIF: "#ac9d7d",
}


@enregistrer("fournisseurs", titre="Fournisseurs", ordre=60,
             description="Fournisseurs en activité, répartition par statut et par zone couverte")
def stats_fournisseurs(ctx):
    suivis = Fournisseur.objects.filter(est_archive=False)
    par_statut = {r["statut"]: r["n"] for r in suivis.values("statut").annotate(n=Count("id"))}
    total = suivis.count()
    livraisons = Livraison.objects.filter(fournisseur__est_archive=False)
    nb_liv = livraisons.count()
    kpis = [
        {"label": "Fournisseurs", "valeur": total, "detail": f"{Fournisseur.objects.filter(est_archive=True).count()} archivé(s)"},
        {"label": "Actifs", "valeur": par_statut.get(Fournisseur.Statut.ACTIF, 0), "detail": "livrent normalement"},
        {"label": "Inactifs", "valeur": par_statut.get(Fournisseur.Statut.INACTIF, 0), "detail": "hors activité"},
        {"label": "À surveiller", "valeur": par_statut.get(Fournisseur.Statut.SOUS_SURVEILLANCE, 0)
         + par_statut.get(Fournisseur.Statut.SUSPENDU, 0), "detail": "suspendus ou sous surveillance"},
    ]
    if nb_liv:
        ponctuelles = livraisons.filter(ponctuel=True).count()
        kpis.append({"label": "Livraisons ponctuelles", "valeur": round(ponctuelles / nb_liv * 100), "suffixe": " %",
                     "detail": f"sur {nb_liv} livraison(s) enregistrée(s)"})
    par_zone = (suivis.values("zone_couverte").annotate(n=Count("id"), capacite=Sum("capacite_livraison"))
                .order_by("-n", "zone_couverte")[:6])
    return {
        "kpis": kpis,
        "graphiques": [
            {"type": "anneau", "titre": "Fournisseurs par statut", "centre": "fournisseurs",
             "items": [{"label": str(label), "value": par_statut.get(code, 0), "color": COULEUR_STATUT[code]}
                       for code, label in Fournisseur.Statut.choices if par_statut.get(code, 0)]},
            {"type": "barres", "titre": "Fournisseurs par zone couverte",
             "items": [{"label": r["zone_couverte"], "value": r["n"]} for r in par_zone]},
        ],
    }

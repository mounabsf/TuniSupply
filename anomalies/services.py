"""Règles métier du module Anomalies & alertes."""
from datetime import timedelta
from difflib import SequenceMatcher

from django.db.models import Count, Q
from django.db.models.functions import TruncDate
from django.utils import timezone

from .models import (Alerte, HistoriqueStatut, SignalementAnomalie, StatutSignalement,
                     TypeAnomalie, Urgence)

# Les signalements d'une même zone sont regroupés dans la même alerte
# tant que celle-ci a été créée il y a moins de FENETRE_JOURS jours.
FENETRE_JOURS = 7

_ORDRE = [Urgence.FAIBLE, Urgence.MOYENNE, Urgence.ELEVEE, Urgence.CRITIQUE]


def calculer_urgence(signalements):
    """Niveau d'urgence d'une alerte, selon le nombre de signalements regroupés :
         1 -> FAIBLE | 2 -> MOYENNE | 3-4 -> ELEVEE | 5 et plus -> CRITIQUE
    Un produit périmé étant un risque sanitaire, il impose au moins ELEVEE."""
    signalements = list(signalements)
    n = len(signalements)
    if n >= 5:
        niveau = Urgence.CRITIQUE
    elif n >= 3:
        niveau = Urgence.ELEVEE
    elif n == 2:
        niveau = Urgence.MOYENNE
    else:
        niveau = Urgence.FAIBLE

    if any(s.type_anomalie == TypeAnomalie.PRODUIT_PERIME for s in signalements):
        niveau = max(niveau, Urgence.ELEVEE, key=_ORDRE.index)
    return niveau


def recalculer_alerte(alerte):
    """Remet à jour le message et l'urgence d'une alerte d'après les signalements qu'elle regroupe.
    Une alerte qui n'en regroupe plus aucun n'a plus de raison d'être : elle est supprimée."""
    liste = list(alerte.signalements.all())
    if not liste:
        alerte.delete()
        return None
    zone = alerte.zone
    types = sorted({s.get_type_anomalie_display() for s in liste})
    alerte.niveau_urgence = calculer_urgence(liste)
    alerte.message = (f"{len(liste)} signalement(s) dans la zone {zone.nom} "
                      f"({zone.gouvernorat}) : {', '.join(types)}")[:255]
    alerte.save()
    return alerte


def rattacher_a_alerte(signalement):
    """Regroupe le signalement dans l'alerte récente de sa zone (ou en crée une).
    Sans commerce (donc sans zone), aucune alerte n'est générée."""
    zone = signalement.zone
    if zone is None:
        return None

    depuis = timezone.now() - timedelta(days=FENETRE_JOURS)
    alerte = (Alerte.objects.filter(zone=zone, date_creation__gte=depuis)
              .order_by("-date_creation").first())
    if alerte is None:
        alerte = Alerte.objects.create(zone=zone)

    alerte.signalements.add(signalement)
    return recalculer_alerte(alerte)


def synchroniser_alertes(signalement, ancienne_zone_id):
    """À appeler après la MODIFICATION d'un signalement.
    - zone inchangée : le signalement reste dans ses alertes, qu'on recalcule (le type a pu changer) ;
    - zone changée (ou commerce retiré) : il quitte ses anciennes alertes (recalculées ou supprimées si
      vides) puis est rattaché à celle de sa nouvelle zone."""
    zone = signalement.zone
    nouvelle_zone_id = zone.pk if zone else None
    if nouvelle_zone_id == ancienne_zone_id:
        for alerte in list(signalement.alertes.all()):
            recalculer_alerte(alerte)
        return
    anciennes = list(signalement.alertes.all())
    signalement.alertes.clear()
    for alerte in anciennes:
        recalculer_alerte(alerte)
    rattacher_a_alerte(signalement)


def supprimer_signalement(signalement):
    """Supprime le signalement puis met à jour (ou supprime si vides) les alertes qui le regroupaient."""
    alertes = list(signalement.alertes.all())
    signalement.delete()
    for alerte in alertes:
        recalculer_alerte(alerte)


def signalements_lies(signalement):
    """Anomalies liées : celles regroupées dans la même alerte, ou visant le même commerce."""
    critere = Q(alertes__in=signalement.alertes.all())
    if signalement.commerce_id:
        critere |= Q(commerce_id=signalement.commerce_id)
    return (SignalementAnomalie.objects.filter(critere).exclude(pk=signalement.pk)
            .select_related("commerce__zone", "inspecteur__user")
            .prefetch_related("alertes").distinct())


def statistiques_signalements(jours=14, queryset=None):
    """Chiffres du tableau de bord de la page Anomalies (tous les signalements)."""
    qs = queryset if queryset is not None else SignalementAnomalie.objects.all()
    aujourdhui = timezone.localdate()
    debut = aujourdhui - timedelta(days=jours - 1)

    par_jour = {r["j"]: r["n"] for r in (
        qs.filter(date_signalement__date__gte=debut)
        .annotate(j=TruncDate("date_signalement")).values("j").annotate(n=Count("id")))}
    evolution = [{"date": (debut + timedelta(days=i)).isoformat(),
                  "n": par_jour.get(debut + timedelta(days=i), 0)} for i in range(jours)]

    par_type = {r["type_anomalie"]: r["n"] for r in qs.values("type_anomalie").annotate(n=Count("id"))}
    par_statut = {r["statut"]: r["n"] for r in qs.values("statut").annotate(n=Count("id"))}
    avec_commerce = qs.exclude(commerce=None)

    return {
        "total": qs.count(),
        "sept_jours": qs.filter(date_signalement__gte=timezone.now() - timedelta(days=7)).count(),
        "sans_commerce": qs.filter(commerce=None).count(),
        "par_statut": {c: par_statut.get(c, 0) for c, _ in StatutSignalement.choices},
        "zones_touchees": avec_commerce.values("commerce__zone").distinct().count(),
        "par_type": [{"code": c, "label": str(l), "n": par_type.get(c, 0)} for c, l in TypeAnomalie.choices],
        "par_zone": [{"zone": r["commerce__zone__nom"], "gouvernorat": r["commerce__zone__gouvernorat"], "n": r["n"]}
                     for r in (avec_commerce.values("commerce__zone__nom", "commerce__zone__gouvernorat")
                               .annotate(n=Count("id")).order_by("-n", "commerce__zone__nom")[:8])],
        "par_gouvernorat": [{"gouvernorat": r["commerce__zone__gouvernorat"], "n": r["n"]}
                            for r in (avec_commerce.values("commerce__zone__gouvernorat")
                                      .annotate(n=Count("id")).order_by("-n", "commerce__zone__gouvernorat")[:6])],
        "top_commerces": [{"commerce": r["commerce__nom_boutique"], "zone": r["commerce__zone__nom"], "n": r["n"]}
                          for r in (avec_commerce.values("commerce__nom_boutique", "commerce__zone__nom")
                                    .annotate(n=Count("id")).order_by("-n", "commerce__nom_boutique")[:5])],
        "evolution": evolution,
    }


def enregistrer_creation(signalement, auteur):
    """Première ligne de l'historique : le signalement vient d'être créé (statut « Nouveau »)."""
    return HistoriqueStatut.objects.create(signalement=signalement, ancien_statut="",
                                           nouveau_statut=signalement.statut, auteur=auteur)


def changer_statut(signalement, nouveau, auteur, note=""):
    """Change le statut et trace le changement. Ne fait rien (retourne None) si le statut est déjà celui-là."""
    if signalement.statut == nouveau:
        return None
    ancien = signalement.statut
    signalement.statut = nouveau
    signalement.save(update_fields=["statut"])
    return HistoriqueStatut.objects.create(signalement=signalement, ancien_statut=ancien,
                                           nouveau_statut=nouveau, auteur=auteur, note=note)


def filtrer_signalements(qs, p):
    """Filtres de la liste (paramètres GET) : type, statut, commerce, zone, gouvernorat,
    date_min / date_max (AAAA-MM-JJ, bornes incluses) et q (recherche texte)."""
    if p.get("type"):
        qs = qs.filter(type_anomalie=p["type"])
    if p.get("statut"):
        qs = qs.filter(statut=p["statut"])
    if p.get("commerce"):
        qs = qs.filter(commerce_id=p["commerce"])
    if p.get("alerte"):
        qs = qs.filter(alertes__id=p["alerte"])
    if p.get("zone"):
        qs = qs.filter(commerce__zone_id=p["zone"])
    if p.get("gouvernorat"):
        qs = qs.filter(commerce__zone__gouvernorat=p["gouvernorat"])
    if p.get("date_min"):
        qs = qs.filter(date_signalement__date__gte=p["date_min"])
    if p.get("date_max"):
        qs = qs.filter(date_signalement__date__lte=p["date_max"])
    q = (p.get("q") or "").strip()
    if q:
        qs = qs.filter(Q(description__icontains=q) | Q(commerce__nom_boutique__icontains=q)
                       | Q(commerce__zone__nom__icontains=q) | Q(commerce__zone__gouvernorat__icontains=q))
    return qs


# Tris autorisés (valeur du paramètre « tri » -> champs SQL) ; « - » devant = ordre décroissant.
TRIS = {
    "date": ["date_signalement", "pk"],
    "type": ["type_anomalie", "date_signalement"],
    "statut": ["statut", "date_signalement"],
    "commerce": ["commerce__nom_boutique", "date_signalement"],
    "zone": ["commerce__zone__nom", "date_signalement"],
}


def trier_signalements(qs, tri):
    """Applique le tri demandé (« date », « -date », « type », ...) ; défaut : plus récents d'abord."""
    inverse = (tri or "").startswith("-")
    champs = TRIS.get((tri or "").lstrip("-"))
    if not champs:
        return qs.order_by("-date_signalement", "-pk")
    return qs.order_by(*[("-" + c if inverse else c) for c in champs])


# ======================================================================
# Anomalies liées : score de lien, groupes, actions de groupe
# ======================================================================
FENETRE_PROCHE_JOURS = 7
SEUIL_DOUBLON = 0.75          # ressemblance minimale des descriptions (0 à 1)
LONGUEUR_MIN_DOUBLON = 15     # pas de comparaison sur des descriptions trop courtes
SEUIL_RECIDIVE = 3            # nombre de signalements d'un même commerce pour parler de récidive

# code du motif -> (libellé, points)
MOTIFS = {
    "alerte": ("Même alerte", 4),
    "commerce": ("Même commerce", 3),
    "zone": ("Même zone", 2),
    "doublon": ("Description similaire", 2),
    "type": ("Même type", 1),
    "periode": ("Période proche", 1),
    "inspecteur": ("Même inspecteur", 1),
}
# Un lien « structurel » est nécessaire : « même type + période proche » seul ne suffit pas à lier deux anomalies.
MOTIFS_STRUCTURELS = {"alerte", "commerce", "zone", "doublon"}


def similarite(a, b):
    """Ressemblance (0 à 1) entre deux descriptions ; 0 si l'une est trop courte pour être comparée."""
    a, b = (a or "").strip().lower(), (b or "").strip().lower()
    if len(a) < LONGUEUR_MIN_DOUBLON or len(b) < LONGUEUR_MIN_DOUBLON:
        return 0.0
    m = SequenceMatcher(None, a, b)
    return m.ratio() if m.quick_ratio() >= SEUIL_DOUBLON else 0.0


def force_du_lien(score):
    return "FORTE" if score >= 6 else "MOYENNE" if score >= 3 else "FAIBLE"


def analyser_liens(signalement, limite=50, queryset=None):
    """Anomalies liées à `signalement`, chacune avec un score, une force (FORTE / MOYENNE / FAIBLE) et ses motifs.
    Retourne une liste triée du lien le plus fort au plus faible : [(signalement, score, force, [motifs])]."""
    s = signalement
    zone_id = s.zone.pk if s.zone else None
    mes_alertes = set(s.alertes.values_list("pk", flat=True))
    marge = timedelta(days=FENETRE_PROCHE_JOURS)

    critere = Q(type_anomalie=s.type_anomalie, date_signalement__range=(s.date_signalement - marge,
                                                                       s.date_signalement + marge))
    if mes_alertes:
        critere |= Q(alertes__in=mes_alertes)
    if s.commerce_id:
        critere |= Q(commerce_id=s.commerce_id)
    if zone_id:
        critere |= Q(commerce__zone_id=zone_id)

    source = queryset if queryset is not None else SignalementAnomalie.objects.all()
    candidats = (source.exclude(pk=s.pk).filter(critere).distinct()
                 .select_related("commerce__zone", "inspecteur__user").prefetch_related("alertes")
                 .annotate(nb_photos_ann=Count("photos", distinct=True),
                           nb_commentaires_ann=Count("commentaires", distinct=True))[:300])

    resultats = []
    for c in candidats:
        codes = set()
        if mes_alertes & {a.pk for a in c.alertes.all()}:
            codes.add("alerte")
        if s.commerce_id and c.commerce_id == s.commerce_id:
            codes.add("commerce")
        if zone_id and c.zone and c.zone.pk == zone_id:
            codes.add("zone")
        if similarite(s.description, c.description) >= SEUIL_DOUBLON:
            codes.add("doublon")
        if not codes & MOTIFS_STRUCTURELS:
            continue
        if c.type_anomalie == s.type_anomalie:
            codes.add("type")
        if abs(c.date_signalement - s.date_signalement) <= marge:
            codes.add("periode")
        if s.inspecteur_id and c.inspecteur_id == s.inspecteur_id:
            codes.add("inspecteur")
        score = sum(MOTIFS[k][1] for k in codes)
        motifs = [{"code": k, "label": MOTIFS[k][0]} for k in MOTIFS if k in codes]
        resultats.append((c, score, force_du_lien(score), motifs))

    resultats.sort(key=lambda r: (-r[1], -r[0].date_signalement.timestamp()))
    return resultats[:limite]


def resume_des_liens(signalement, liens):
    """Chiffres clés affichés en haut de la page : taille du groupe, étendue, urgence, avancement."""
    groupe = [signalement] + [r[0] for r in liens]
    statuts = {code: 0 for code, _ in StatutSignalement.choices}
    for g in groupe:
        statuts[g.statut] += 1
    niveaux = [a.niveau_urgence for a in signalement.alertes.all()]
    urgence = max(niveaux, key=_ORDRE.index) if niveaux else None
    return {
        "nb_liees": len(liens),
        "nb_commerces": len({g.commerce_id for g in groupe if g.commerce_id}),
        "nb_zones": len({g.zone.pk for g in groupe if g.zone}),
        "urgence": urgence,
        "urgence_label": str(Urgence(urgence).label) if urgence else None,
        "statuts": statuts,
        "nb_ouverts": statuts["NOUVEAU"] + statuts["EN_COURS"],
    }


def _carte_groupe(cle, titre, sous_titre, sigs, **extra):
    """Description commune d'un groupe de signalements (pour la page d'accueil des anomalies liées)."""
    statuts = {code: 0 for code, _ in StatutSignalement.choices}
    types = {}
    for g in sigs:
        statuts[g.statut] += 1
        types[g.get_type_anomalie_display()] = types.get(g.get_type_anomalie_display(), 0) + 1
    return {
        "cle": cle, "titre": titre, "sous_titre": sous_titre, "nb": len(sigs),
        "nb_ouverts": statuts["NOUVEAU"] + statuts["EN_COURS"], "statuts": statuts,
        "types": [{"label": k, "n": n} for k, n in sorted(types.items(), key=lambda t: -t[1])],
        "ids": [g.pk for g in sigs], "derniere_date": max(g.date_signalement for g in sigs),
        **extra,
    }


def groupes_anomalies(max_doublons=20):
    """Les trois sortes de groupes : alertes de zone, commerces récidivistes, doublons probables."""
    alertes = []
    for a in Alerte.objects.select_related("zone").prefetch_related("signalements"):
        sigs = list(a.signalements.all())
        if len(sigs) >= 2:
            alertes.append(_carte_groupe(f"alerte-{a.pk}", f"Alerte · {a.zone.nom}", a.zone.gouvernorat, sigs,
                                         alerte=a.pk, urgence=a.niveau_urgence,
                                         urgence_label=a.get_niveau_urgence_display()))
    alertes.sort(key=lambda g: (-_ORDRE.index(g["urgence"]), -g["nb_ouverts"], -g["nb"]))

    recidivistes = []
    lignes = (SignalementAnomalie.objects.exclude(commerce=None).values("commerce")
              .annotate(n=Count("id")).filter(n__gte=SEUIL_RECIDIVE).order_by("-n")[:30])
    for ligne in lignes:
        sigs = list(SignalementAnomalie.objects.filter(commerce_id=ligne["commerce"]).select_related("commerce__zone"))
        c = sigs[0].commerce
        recidivistes.append(_carte_groupe(f"commerce-{c.pk}", c.nom_boutique, f"{c.zone.nom} · {c.zone.gouvernorat}",
                                          sigs, commerce=c.pk))
    recidivistes.sort(key=lambda g: (-g["nb_ouverts"], -g["nb"]))

    # doublons : même commerce, même type, descriptions très proches, parmi les 100 derniers signalements non rejetés
    recents = list(SignalementAnomalie.objects.exclude(statut=StatutSignalement.REJETE)
                   .select_related("commerce__zone").order_by("-date_signalement")[:100])
    paires = []
    for i, x in enumerate(recents):
        for y in recents[i + 1:]:
            # un vrai doublon concerne le même commerce et le même type d'anomalie
            if x.type_anomalie != y.type_anomalie or not x.commerce_id or x.commerce_id != y.commerce_id:
                continue
            ratio = similarite(x.description, y.description)
            if ratio >= SEUIL_DOUBLON:
                a, b = sorted((x, y), key=lambda g: g.pk)       # a = le plus ancien (l'original)
                paires.append({"similarite": round(ratio * 100),
                               "original": _resume_court(a), "doublon": _resume_court(b)})
    paires.sort(key=lambda p: -p["similarite"])
    return {"alertes": alertes, "recidivistes": recidivistes, "doublons": paires[:max_doublons]}


def _resume_court(s):
    return {"id": s.pk, "commerce_nom": s.commerce.nom_boutique if s.commerce_id else None,
            "type_label": s.get_type_anomalie_display(), "type_anomalie": s.type_anomalie,
            "statut": s.statut, "description": s.description, "date_signalement": s.date_signalement}


def changer_statut_groupe(ids, nouveau, auteur, note=""):
    """Applique le même statut à plusieurs signalements (chaque changement est tracé). Retourne le nombre modifié."""
    modifies = 0
    for s in SignalementAnomalie.objects.filter(pk__in=ids):
        if changer_statut(s, nouveau, auteur, note):
            modifies += 1
    return modifies


def marquer_doublon(signalement, original, auteur):
    """Rejette `signalement` comme doublon de `original` (motif automatique dans l'historique)."""
    return changer_statut(signalement, StatutSignalement.REJETE, auteur, f"Doublon du #{original.pk}")

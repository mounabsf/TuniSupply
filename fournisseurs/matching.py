"""7.5 - Recommandation automatique du meilleur grossiste pour un commerçant.

7.5.1 Critères de matching
    Chaque grossiste actif reçoit une note de 0 à 1 sur trois critères, combinés
    par une moyenne pondérée (somme des poids = 1) :

    - distance  (40 %) : kilomètres entre la zone du commerçant et la zone couverte
                         la plus proche du grossiste. 0 km -> 1, >= DISTANCE_MAX_KM -> 0.
    - fiabilité (35 %) : part des livraisons conformes ET ponctuelles, lissée pour
                         qu'un grossiste avec 1 seule livraison réussie ne batte pas
                         un grossiste éprouvé (voir `fiabilite_lissee`).
    - capacité  (25 %) : marge de capacité par rapport à la quantité demandée.
                         capacité = quantité -> 0,5 ; capacité >= 2 x quantité -> 1.

    Éliminatoires : grossiste archivé ou non ACTIF, capacité < quantité demandée.
    Ceux-ci sont renvoyés à part, avec la raison, pour rester explicables.

7.5.2 Algorithme : `recommander_grossistes()`, exposé par
    GET /api/fournisseurs/recommandation/?zone=Sfax&quantite=1200&limite=5
"""
import math
import unicodedata
from decimal import Decimal

from django.db.models import Count, Q

from .models import Fournisseur

POIDS = {"distance": 0.40, "fiabilite": 0.35, "capacite": 0.25}

DISTANCE_MAX_KM = 300          # au-delà, la note de distance est nulle
DISTANCE_ZONE_INCONNUE = 0.3   # note neutre-basse si la zone du grossiste n'est pas reconnue
FIABILITE_A_PRIORI = 0.5       # note supposée sans historique
FIABILITE_POIDS_A_PRIORI = 5   # "nombre de livraisons fictives" qui tirent vers l'a priori

# Centres approximatifs des gouvernorats (latitude, longitude).
GOUVERNORATS = {
    "tunis": (36.80, 10.18), "ariana": (36.86, 10.19), "ben arous": (36.75, 10.23),
    "manouba": (36.81, 10.09), "nabeul": (36.45, 10.74), "zaghouan": (36.40, 10.14),
    "bizerte": (37.27, 9.87), "beja": (36.73, 9.18), "jendouba": (36.50, 8.78),
    "le kef": (36.17, 8.71), "siliana": (36.08, 9.37), "sousse": (35.83, 10.64),
    "monastir": (35.78, 10.83), "mahdia": (35.50, 11.06), "kairouan": (35.68, 10.10),
    "kasserine": (35.17, 8.83), "sidi bouzid": (35.04, 9.49), "sfax": (34.74, 10.76),
    "gafsa": (34.43, 8.78), "tozeur": (33.92, 8.13), "kebili": (33.70, 8.97),
    "gabes": (33.88, 10.10), "medenine": (33.35, 10.50), "tataouine": (32.93, 10.45),
}

# Appellations courantes -> gouvernorat(s).
ALIAS = {
    "grand tunis": ["tunis", "ariana", "ben arous", "manouba"],
    "kef": ["le kef"],
    "djerba": ["medenine"],
    "hammamet": ["nabeul"],
}


class ZoneInconnue(ValueError):
    pass


def _normaliser(texte):
    sans_accents = unicodedata.normalize("NFD", texte)
    sans_accents = "".join(c for c in sans_accents if unicodedata.category(c) != "Mn")
    return " ".join(sans_accents.lower().replace("-", " ").split())


def points_de_zone(texte):
    """Liste de coordonnées pour un texte de zone ("Sousse, Monastir", "Grand Tunis"...).
    Les éléments non reconnus sont ignorés ; liste vide si rien n'est reconnu."""
    points = []
    for morceau in texte.replace(";", ",").replace("/", ",").split(","):
        cle = _normaliser(morceau)
        for nom in ALIAS.get(cle, [cle]):
            if nom in GOUVERNORATS:
                points.append(GOUVERNORATS[nom])
    return points


def distance_km(a, b):
    """Distance à vol d'oiseau (haversine)."""
    lat1, lon1, lat2, lon2 = map(math.radians, (*a, *b))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 6371 * 2 * math.asin(math.sqrt(h))


def note_distance(km):
    if km is None:
        return DISTANCE_ZONE_INCONNUE
    return max(0.0, 1 - km / DISTANCE_MAX_KM)


def fiabilite_lissee(bonnes, total):
    """Part de livraisons réussies, tirée vers 50 % quand l'historique est court."""
    return (bonnes + FIABILITE_A_PRIORI * FIABILITE_POIDS_A_PRIORI) / (total + FIABILITE_POIDS_A_PRIORI)


def note_capacite(capacite, quantite):
    ratio = Decimal(str(capacite)) / (Decimal("2") * Decimal(str(quantite)))
    return float(min(Decimal("1"), ratio))


def recommander_grossistes(zone, quantite, limite=5):
    """Classe les grossistes pour un commerçant situé en `zone` qui veut `quantite`.

    Renvoie {"recommandations": [...], "exclus": [...]}. Lève ZoneInconnue si la zone
    du commerçant n'est pas un gouvernorat connu, ValueError si la quantité est <= 0.
    """
    quantite = Decimal(quantite)
    if quantite <= 0:
        raise ValueError("La quantité demandée doit être supérieure à 0.")
    origine = points_de_zone(zone)
    if not origine:
        raise ZoneInconnue(f"Zone inconnue : « {zone} ». Indiquez un gouvernorat (ex. Sfax, Sousse).")
    origine = origine[0]

    candidats = Fournisseur.objects.annotate(
        nb_livraisons=Count("livraisons"),
        nb_bonnes=Count("livraisons", filter=Q(livraisons__conforme=True, livraisons__ponctuel=True)),
    )

    classes, exclus = [], []
    for f in candidats:
        if f.est_archive:
            exclus.append(_exclu(f, "Fournisseur archivé"))
            continue
        if f.statut != Fournisseur.Statut.ACTIF:
            exclus.append(_exclu(f, f"Statut « {f.get_statut_display()} »"))
            continue
        if f.capacite_livraison < quantite:
            exclus.append(_exclu(f, "Capacité insuffisante pour la quantité demandée"))
            continue

        zones = points_de_zone(f.zone_couverte)
        km = min(distance_km(origine, p) for p in zones) if zones else None
        notes = {
            "distance": note_distance(km),
            "fiabilite": fiabilite_lissee(f.nb_bonnes, f.nb_livraisons),
            "capacite": note_capacite(f.capacite_livraison, quantite),
        }
        score = sum(POIDS[c] * notes[c] for c in POIDS)
        classes.append({
            "id": f.id,
            "nom": f.nom,
            "zone_couverte": f.zone_couverte,
            "capacite_livraison": f.capacite_livraison,
            "statut": f.statut,
            "score": round(score * 100),
            "distance_km": None if km is None else round(km),
            "score_fiabilite": round(f.nb_bonnes * 100 / f.nb_livraisons) if f.nb_livraisons else None,
            "nb_livraisons": f.nb_livraisons,
            "criteres": {c: round(notes[c] * 100) for c in POIDS},
        })

    classes.sort(key=lambda r: (-r["score"], r["distance_km"] is None, r["distance_km"] or 0, r["nom"]))
    for rang, r in enumerate(classes, start=1):
        r["rang"] = rang
    return {"recommandations": classes[:limite], "exclus": exclus}


def _exclu(f, raison):
    return {"id": f.id, "nom": f.nom, "raison": raison}
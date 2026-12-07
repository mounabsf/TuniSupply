from collections import defaultdict
from decimal import Decimal, ROUND_FLOOR, ROUND_HALF_UP
from math import asin, cos, radians, sin, sqrt

import numpy as np
from django.db.models import Sum
from django.utils import timezone
from sklearn.cluster import DBSCAN

from logistique.models import OperationRessource, StatutOperation
from ressources.models import EtatLot, RessourceSubventionnee

from .models import DemandeAllocation, StatutDemande



def calculer_score(demande):
    """
    Calcule un indice moyen de conformité aux plafonds officiels.

    - Quantité <= plafond : 100 points.
    - Quantité > plafond : diminution proportionnelle.
    - Dépassement >= 100 % : 0 point.

    Chaque ligne de produit possède le même poids.
    """

    lignes = list(
        demande.lignes.select_related("produit").all()
    )

    if not lignes:
        return Decimal("0.00")

    scores = []

    for ligne in lignes:
        quantite = ligne.quantite_demandee
        plafond = ligne.produit.plafond_ministere

        # Pas de calcul sans plafond officiel valide.
        if plafond is None or plafond <= 0:
            continue

        if quantite < 0:
            continue

        if quantite <= plafond:
            score = Decimal("100")
        else:
            ratio = quantite / plafond
            score = max(
                Decimal("0"),
                Decimal("100") * (Decimal("2") - ratio)
            )

        scores.append(score)

    if not scores:
        return Decimal("0.00")

    moyenne = sum(scores) / Decimal(len(scores))

    return moyenne.quantize(
        Decimal("0.01"),
        rounding=ROUND_HALF_UP
    )


RAYON_TERRE_KM = 6371.0088


def distance_km(lat1, lng1, lat2, lng2):
    """Distance à vol d'oiseau (formule de Haversine), en kilomètres."""
    lat1, lng1, lat2, lng2 = map(radians, (lat1, lng1, lat2, lng2))
    h = sin((lat2 - lat1) / 2) ** 2 + cos(lat1) * cos(lat2) * sin((lng2 - lng1) / 2) ** 2
    return 2 * RAYON_TERRE_KM * asin(sqrt(h))


def _consolider_produits(demandes):
    """Additionne les quantités par produit pour une liste de demandes."""
    produits = {}
    for demande in demandes:
        for ligne in demande.lignes.all():
            p = produits.setdefault(ligne.produit_id, {
                "produit_id": ligne.produit_id,
                "produit_nom": ligne.produit.nom,
                "quantite_totale": Decimal("0"),
                "_demandes": set(),
            })
            p["quantite_totale"] += ligne.quantite_demandee
            p["_demandes"].add(demande.id)

    resultat = [
        {
            "produit_id": p["produit_id"],
            "produit_nom": p["produit_nom"],
            "quantite_totale": float(p["quantite_totale"]),
            "nombre_demandes": len(p["_demandes"]),
        }
        for p in produits.values()
    ]
    # Les produits les plus demandés d'abord.
    resultat.sort(key=lambda p: (-p["quantite_totale"], p["produit_nom"]))
    return resultat


def regrouper_demandes_geographiquement(rayon_km=2, min_commerces=3):
    """
    Regroupe les commerces proches avec DBSCAN (distance de Haversine).

    Paramètres :
        rayon_km : distance maximale entre deux commerces voisins.
        min_commerces : nombre minimal de commerces pour former un groupe.

    Seules les demandes EN_ATTENTE sont prises en compte.
    Les groupes sont renvoyés par ordre de priorité (plus de demandes d'abord),
    numérotés 1, 2, 3... ; les commerces isolés viennent ensuite.
    """

    if not 0 < rayon_km <= 50:
        raise ValueError("Le rayon doit être compris entre 0 et 50 km.")

    if not 2 <= min_commerces <= 100:
        raise ValueError("Le minimum doit être compris entre 2 et 100 commerces.")

    demandes = list(
        DemandeAllocation.objects
        .filter(statut=StatutDemande.EN_ATTENTE)
        .select_related("commerce", "commerce__zone")
        .prefetch_related("lignes__produit")
        .order_by("id")
    )

    # 1. Commerces concernés, séparés selon qu'ils ont une position GPS ou non.
    commerces = {}
    sans_position = {}

    for demande in demandes:
        commerce = demande.commerce

        if commerce.latitude is None or commerce.longitude is None:
            fiche = sans_position.setdefault(commerce.id, {
                "id": commerce.id,
                "nom": commerce.nom_boutique,
                "adresse": commerce.adresse,
                "gouvernorat": commerce.zone.gouvernorat,
                "nombre_demandes": 0,
            })
            fiche["nombre_demandes"] += 1
            continue

        latitude = float(commerce.latitude)
        longitude = float(commerce.longitude)

        if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
            continue

        fiche = commerces.setdefault(commerce.id, {
            "id": commerce.id,
            "nom": commerce.nom_boutique,
            "adresse": commerce.adresse,
            "gouvernorat": commerce.zone.gouvernorat,
            "latitude": latitude,
            "longitude": longitude,
            "demandes": [],
        })
        fiche["demandes"].append(demande)

    reponse = {
        "rayon_km": rayon_km,
        "min_commerces": min_commerces,
        "nombre_groupes": 0,
        "nombre_isoles": 0,
        "nombre_commerces": len(commerces),
        "nombre_demandes": 0,
        "groupes": [],
        "commerces_sans_position": list(sans_position.values()),
    }

    if not commerces:
        reponse["message"] = (
            "Aucune demande en attente n'a de commerce localisé."
            if sans_position else
            "Aucune demande en attente pour le moment."
        )
        return reponse

    # 2. DBSCAN avec la distance de Haversine (coordonnées en radians).
    liste_commerces = list(commerces.values())
    coordonnees = np.radians([[c["latitude"], c["longitude"]] for c in liste_commerces])

    labels = DBSCAN(
        eps=rayon_km / RAYON_TERRE_KM,
        min_samples=min_commerces,
        metric="haversine",
        algorithm="ball_tree",
    ).fit_predict(coordonnees)

    membres_par_groupe = defaultdict(list)
    for commerce, label in zip(liste_commerces, labels):
        cle = f"ISOLE-{commerce['id']}" if label == -1 else f"GROUPE-{label}"
        membres_par_groupe[cle].append(commerce)

    # 3. Consolidation des demandes et des quantités par groupe.
    groupes = []
    for cle, membres in membres_par_groupe.items():
        demandes_groupe = [d for c in membres for d in c["demandes"]]

        latitude_centre = sum(c["latitude"] for c in membres) / len(membres)
        longitude_centre = sum(c["longitude"] for c in membres) / len(membres)

        # Rayon réel du groupe : distance du centre au commerce le plus éloigné.
        etendue_km = max(
            distance_km(latitude_centre, longitude_centre, c["latitude"], c["longitude"])
            for c in membres
        )

        groupes.append({
            "id": cle,
            "isole": cle.startswith("ISOLE-"),
            "nombre_commerces": len(membres),
            "nombre_demandes": len(demandes_groupe),
            "latitude_centre": latitude_centre,
            "longitude_centre": longitude_centre,
            "etendue_km": round(etendue_km, 3),
            "commerces": [
                {
                    "id": c["id"],
                    "nom": c["nom"],
                    "adresse": c["adresse"],
                    "gouvernorat": c["gouvernorat"],
                    "latitude": c["latitude"],
                    "longitude": c["longitude"],
                    "nombre_demandes": len(c["demandes"]),
                    "produits": _consolider_produits(c["demandes"]),
                }
                for c in sorted(membres, key=lambda c: c["nom"])
            ],
            "produits": _consolider_produits(demandes_groupe),
        })

    # 4. Priorité : les vrais groupes d'abord (plus de demandes, puis plus de
    #    commerces), puis les isolés. Numérotation dans cet ordre.
    groupes.sort(key=lambda g: (g["isole"], -g["nombre_demandes"], -g["nombre_commerces"], g["id"]))
    numero = 0
    for g in groupes:
        if g["isole"]:
            g["numero"] = None
        else:
            numero += 1
            g["numero"] = numero

    reponse.update({
        "nombre_groupes": numero,
        "nombre_isoles": sum(g["isole"] for g in groupes),
        "nombre_demandes": sum(g["nombre_demandes"] for g in groupes),
        "groupes": groupes,
    })
    return reponse


def stock_disponible_par_produit():
    """Quantités centrales utilisables, diminuées des lots déjà réservés."""
    aujourd_hui = timezone.localdate()
    lots = RessourceSubventionnee.objects.filter(
        conforme=True,
        date_peremption__gte=aujourd_hui,
    )
    reservations = dict(
        OperationRessource.objects.filter(
            consommee=False,
            operation__statut_livraison__in=[
                StatutOperation.PLANIFIEE,
                StatutOperation.EN_COURS,
            ],
        ).values("ressource_id").annotate(total=Sum("quantite")).values_list(
            "ressource_id", "total"
        )
    )
    disponibilites = defaultdict(lambda: Decimal("0"))
    for lot in lots:
        reservee = reservations.get(lot.pk, Decimal("0"))
        nom_normalise = lot.type_ressource.strip().casefold()
        disponibilites[nom_normalise] += max(
            Decimal("0"),
            lot.quantite_totale_lot - reservee,
        )
    return disponibilites


def calculer_affectation(demandes):
    """
    Règles:
    1. score légitime décroissant, puis demande la plus ancienne;
    2. si un produit est insuffisant, il est réparti au prorata des besoins;
    3. les attributions restantes sont arrondies au centime en faveur des
       demandes prioritaires.
    """
    disponibilites = stock_disponible_par_produit()
    demandes = list(demandes)
    demandes.sort(
        key=lambda demande: (
            -demande.score_legitime,
            demande.date_demande,
            demande.pk,
        )
    )

    besoins = defaultdict(list)
    for demande in demandes:
        if demande.statut != "EN_ATTENTE":
            continue
        for ligne in demande.lignes.select_related("produit").all():
            nom_normalise = ligne.produit.nom.strip().casefold()
            besoins[nom_normalise].append((demande, ligne))

    resultat_par_demande = {
        demande.pk: {
            "demande_id": demande.pk,
            "commerce_id": demande.commerce_id,
            "commerce": demande.commerce.nom_boutique,
            "zone": demande.commerce.zone.nom,
            "score_legitime": str(demande.score_legitime),
            "lignes": [],
        }
        for demande in demandes
    }
    quantites_totales = defaultdict(lambda: Decimal("0"))
    demande_count = defaultdict(int)

    for nom, lignes in besoins.items():
        for demande, ligne in lignes:
            quantites_totales[nom] += ligne.quantite_demandee
            demande_count[nom] += 1

    for nom, lignes in besoins.items():
        disponible = disponibilites[nom]
        total_demande = quantites_totales[nom]
        lignes.sort(
            key=lambda paire: (
                -paire[0].score_legitime,
                paire[0].date_demande,
                paire[0].pk,
                paire[1].pk,
            )
        )

        if disponible >= total_demande:
            quota = total_demande if total_demande == disponible else None
        else:
            quota = None

        reste_total = disponible
        for demande, ligne in lignes:
            demandee = ligne.quantite_demandee
            if quota is not None:
                accordee = demandee
            elif total_demande <= 0:
                accordee = Decimal("0")
            else:
                accordee = (
                    disponible * demandee / total_demande
                ).quantize(Decimal("0.01"), rounding=ROUND_FLOOR)
            accordee = min(demandee, max(Decimal("0"), accordee))
            reste_total -= accordee

            resultat_par_demande[demande.pk]["lignes"].append({
                "ligne_id": ligne.pk,
                "produit_id": ligne.produit_id,
                "produit": ligne.produit.nom,
                "quantite_demandee": str(demandee),
                "quantite_accordee": str(accordee),
                "manque": str(max(Decimal("0"), demandee - accordee)),
            })

        # Allouer les centimes restants aux demandes prioritaires.
        if reste_total > 0:
            for demande, ligne in lignes:
                if reste_total <= 0:
                    break
                demandee = ligne.quantite_demandee
                ligne_resultat = next(
                    item for item in resultat_par_demande[demande.pk]["lignes"]
                    if item["ligne_id"] == ligne.pk
                )
                accordee = Decimal(ligne_resultat["quantite_accordee"])
                complement = min(
                    demandee - accordee,
                    reste_total,
                )
                if complement > 0:
                    nouvelle = accordee + complement
                    ligne_resultat["quantite_accordee"] = str(nouvelle)
                    ligne_resultat["manque"] = str(demandee - nouvelle)
                    reste_total -= complement

    affectations = [
        resultat for resultat in resultat_par_demande.values()
        if resultat["lignes"]
    ]
    demande_ids = {item["demande_id"] for item in affectations}
    non_accordees = [
        demande.pk for demande in demandes
        if demande.pk not in demande_ids
    ]

    return {
        "stock_disponible": {
            nom: str(quantite)
            for nom, quantite in sorted(disponibilites.items())
        },
        "affectations": affectations,
        "nb_demandes": len(demandes),
        "nb_demandes_affectees": len(demandes) - len(non_accordees),
        "regles": {
            "priorite": "Score légitime décroissant, puis demande la plus ancienne",
            "rationnement": "Répartition proportionnelle au besoin si le stock est insuffisant",
        },
    }

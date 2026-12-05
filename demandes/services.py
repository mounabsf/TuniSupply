
from decimal import Decimal, ROUND_HALF_UP
from collections import defaultdict
from math import radians

import numpy as np
from sklearn.cluster import DBSCAN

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


def regrouper_demandes_geographiquement(
    rayon_km=2,
    min_commerces=3
):
    """
    Regroupe dynamiquement les commerces proches avec DBSCAN.

    Paramètres :
        rayon_km : rayon de proximité en kilomètres.
        min_commerces : nombre minimal de commerces pour former
                        un cluster.

    Seules les demandes EN_ATTENTE sont prises en compte.
    """

    if not 0 < rayon_km <= 50:
        raise ValueError("Le rayon doit être compris entre 0 et 50 km.")

    if not 2 <= min_commerces <= 100:
        raise ValueError("min_commerces doit être compris entre 2 et 100.")

    demandes = list(
        DemandeAllocation.objects
        .filter(statut=StatutDemande.EN_ATTENTE)
        .select_related(
            "commerce",
            "commerce__zone"
        )
        .prefetch_related(
            "lignes__produit"
        )
    )

    # 1. Récupération des commerces ayant des coordonnées GPS.
    commerces = {}

    for demande in demandes:
        commerce = demande.commerce

        if commerce.latitude is None or commerce.longitude is None:
            continue

        latitude = float(commerce.latitude)
        longitude = float(commerce.longitude)

        if not (-90 <= latitude <= 90 and -180 <= longitude <= 180):
            continue

        commerces[commerce.id] = {
            "id": commerce.id,
            "nom": commerce.nom_boutique,
            "adresse": commerce.adresse,
            "gouvernorat": commerce.zone.gouvernorat,
            "latitude": latitude,
            "longitude": longitude,
            "demandes": [],
        }

    if not commerces:
        return {
            "rayon_km": rayon_km,
            "min_commerces": min_commerces,
            "nombre_groupes": 0,
            "nombre_commerces": 0,
            "groupes": [],
            "message": "Aucun commerce avec des coordonnées GPS valides."
        }

    # 2. Association des demandes aux commerces.
    for demande in demandes:
        commerce_id = demande.commerce_id

        if commerce_id in commerces:
            commerces[commerce_id]["demandes"].append(demande)

    # 3. Conversion des coordonnées en radians.
    liste_commerces = list(commerces.values())

    coordonnees = np.radians([
        [c["latitude"], c["longitude"]]
        for c in liste_commerces
    ])

    # 4. Application de DBSCAN avec la distance Haversine.
    epsilon = rayon_km / RAYON_TERRE_KM

    modele = DBSCAN(
        eps=epsilon,
        min_samples=min_commerces,
        metric="haversine",
        algorithm="ball_tree"
    )

    labels = modele.fit_predict(coordonnees)

    # 5. Construction dynamique des groupes.
    groupes = defaultdict(list)

    for commerce, label in zip(liste_commerces, labels):

        if label == -1:
            # Chaque commerce isolé reste identifiable.
            identifiant = f"ISOLÉ-{commerce['id']}"
        else:
            identifiant = f"GROUPE-{label + 1}"

        groupes[identifiant].append(commerce)

    resultat = []

    # 6. Consolidation des demandes et des quantités.
    for identifiant, membres in groupes.items():

        produits = {}
        ids_demandes = set()
        nombre_demandes = 0

        for commerce in membres:

            for demande in commerce["demandes"]:

                ids_demandes.add(demande.id)
                nombre_demandes += 1

                for ligne in demande.lignes.all():

                    produit_id = ligne.produit_id

                    if produit_id not in produits:
                        produits[produit_id] = {
                            "produit_id": produit_id,
                            "produit_nom": ligne.produit.nom,
                            "quantite_totale": 0.0,
                            "nombre_demandes": 0,
                            "_demandes": set(),
                        }

                    produit = produits[produit_id]

                    produit["quantite_totale"] += float(
                        ligne.quantite_demandee
                    )

                    produit["_demandes"].add(demande.id)

        liste_produits = []

        for produit in produits.values():
            produit["nombre_demandes"] = len(
                produit["_demandes"]
            )
            del produit["_demandes"]

            liste_produits.append(produit)

        # Centre approximatif du groupe.
        latitude_centre = sum(
            c["latitude"] for c in membres
        ) / len(membres)

        longitude_centre = sum(
            c["longitude"] for c in membres
        ) / len(membres)

        resultat.append({
            "id": identifiant,
            "isole": identifiant.startswith("ISOLÉ-"),
            "nombre_commerces": len(membres),
            "nombre_demandes": len(ids_demandes),
            "latitude_centre": latitude_centre,
            "longitude_centre": longitude_centre,

            "commerces": [
                {
                    "id": c["id"],
                    "nom": c["nom"],
                    "adresse": c["adresse"],
                    "latitude": c["latitude"],
                    "longitude": c["longitude"],
                    "nombre_demandes": len(c["demandes"]),
                }
                for c in membres
            ],

            "produits": liste_produits,
        })

    return {
        "rayon_km": rayon_km,
        "min_commerces": min_commerces,
        "nombre_groupes": sum(
            not g["isole"] for g in resultat
        ),
        "nombre_commerces": len(liste_commerces),
        "nombre_demandes": sum(
            g["nombre_demandes"] for g in resultat
        ),
        "groupes": resultat,
    }

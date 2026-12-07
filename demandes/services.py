from collections import defaultdict
from decimal import Decimal, ROUND_FLOOR

import numpy as np
from sklearn.cluster import DBSCAN

from django.db.models import Sum
from django.utils import timezone

from logistique.models import OperationRessource, StatutOperation
from ressources.models import EtatLot, RessourceSubventionnee

from .models import DemandeAllocation, StatutDemande


def calculer_score(demande):
    """Score 0-100 : compare chaque quantité au plafond officiel du ministère.
    <= plafond  -> 100
    au-dessus   -> baisse proportionnelle au dépassement (0 si le double ou plus)."""
    lignes = demande.lignes.select_related("produit")
    if not lignes:
        return Decimal("0")
    total = Decimal("0")
    for l in lignes:
        ratio = l.quantite_demandee / l.produit.plafond_ministere
        score = Decimal("100") if ratio <= 1 else max(Decimal("0"), 100 - (ratio - 1) * 100)
        total += score
    return round(total / len(lignes), 2)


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

from collections import defaultdict
from decimal import Decimal, ROUND_FLOOR

from django.db.models import Sum
from django.utils import timezone

from logistique.models import OperationRessource, StatutOperation
from ressources.models import EtatLot, RessourceSubventionnee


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
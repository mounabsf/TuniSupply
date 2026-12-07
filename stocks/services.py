from collections import defaultdict
from datetime import timedelta
from decimal import Decimal
from math import ceil, floor

from django.db.models import (
    IntegerField,
    OuterRef,
    Subquery,
    Sum,
    Value,
)
from django.db.models.functions import Coalesce
from django.utils import timezone

from demandes.models import LigneDemande, StatutDemande

from .models import MouvementStock, Stock, TypeMouvementStock

PERIODE_VENTES_JOURS = 30
TYPES_CONSOMMATION = (TypeMouvementStock.VENTE, TypeMouvementStock.SORTIE)


def annoter_rythme_vente(queryset):
    debut = timezone.localdate() - timedelta(days=PERIODE_VENTES_JOURS - 1)
    ventes = (
        MouvementStock.objects.filter(
            commerce_id=OuterRef("commerce_id"),
            produit_id=OuterRef("produit_id"),
            type_mouvement__in=TYPES_CONSOMMATION,
            cree_le__date__gte=debut,
        )
        .values("stock_id")
        .annotate(total=Sum("quantite"))
        .values("total")[:1]
    )
    return queryset.annotate(
        sorties_30j=Coalesce(
            Subquery(ventes, output_field=IntegerField()),
            Value(0),
            output_field=IntegerField(),
        )
    )


def calculer_jours_couverture(quantite, sorties_30j):
    if quantite <= 0:
        return Decimal("0.0")
    if sorties_30j <= 0:
        return None
    jours = Decimal(quantite) * PERIODE_VENTES_JOURS / Decimal(sorties_30j)
    return jours.quantize(Decimal("0.1"))


def _priorite(quantite, sorties_30j):
    jours = calculer_jours_couverture(quantite, sorties_30j)
    return floor(jours) if jours is not None else float("inf"), jours


def _partager_equitable(recipients, disponible):
    allocations = {commerce_id: 0 for commerce_id in recipients}
    besoins = {
        commerce_id: data["besoin"]
        for commerce_id, data in recipients.items()
        if data["besoin"] > 0
    }
    reste = disponible
    while reste > 0 and besoins:
        commerces = sorted(besoins)
        base, surplus = divmod(reste, len(commerces))
        progres = 0
        for index, commerce_id in enumerate(commerces):
            part = base + (1 if index < surplus else 0)
            if part == 0:
                continue
            attribue = min(part, besoins[commerce_id])
            allocations[commerce_id] += attribue
            besoins[commerce_id] -= attribue
            progres += attribue
        if progres == 0:
            break
        reste -= progres
        besoins = {key: value for key, value in besoins.items() if value > 0}
    return allocations


def calculer_previsualisation_affectations():
    stocks = list(
        annoter_rythme_vente(
            Stock.objects.filter(actif=True, produit__actif=True).select_related(
                "commerce__zone", "produit"
            )
        )
    )
    stock_par_cle = {(item.commerce_id, item.produit_id): item for item in stocks}
    demandes = (
        LigneDemande.objects.filter(demande__statut=StatutDemande.EN_ATTENTE)
        .exclude(produit__indisponible_national=True)
        .filter(produit__actif=True)
        .select_related("demande__commerce__zone", "produit", "demande")
        .order_by("demande__date_demande", "pk")
    )
    recipients = defaultdict(lambda: defaultdict(lambda: {"besoin": 0, "lignes": []}))
    produits = {}
    commerces_demandes = {}
    for ligne in demandes:
        reste = ligne.quantite_demandee - ligne.quantite_accordee
        besoin = max(0, floor(reste))
        if not besoin:
            continue
        commerce_id = ligne.demande.commerce_id
        produit_id = ligne.produit_id
        recipients[produit_id][commerce_id]["besoin"] += besoin
        recipients[produit_id][commerce_id]["lignes"].append(
            {"id": ligne.pk, "besoin": besoin}
        )
        produits[produit_id] = ligne.produit
        commerces_demandes[commerce_id] = ligne.demande.commerce

    resultats = []
    for produit_id in sorted(recipients):
        produit = produits[produit_id]
        besoins = recipients[produit_id]
        stocks_produit = [stock for stock in stocks if stock.produit_id == produit_id]
        for commerce_id, data in besoins.items():
            data["besoin_demande"] = data["besoin"]
            stock = stock_par_cle.get((commerce_id, produit_id))
            limites_capacite = []
            if stock and stock.capacite_max is not None:
                limites_capacite.append(stock.capacite_max)
            if stock and stock.sorties_30j:
                limites_capacite.append(
                    ceil(
                        stock.sorties_30j
                        * stock.duree_rotation_cible_jours
                        / PERIODE_VENTES_JOURS
                    )
                )
            if limites_capacite:
                capacite_effective = min(limites_capacite)
                data["besoin"] = min(
                    data["besoin"],
                    max(0, capacite_effective - stock.quantite),
                )
        donateurs = []
        for stock in stocks_produit:
            if stock.commerce_id in besoins:
                continue
            surplus = max(0, stock.quantite - stock.seuil_critique_effectif)
            if surplus:
                donateurs.append(
                    {
                        "stock": stock,
                        "commerce_id": stock.commerce_id,
                        "disponible": surplus,
                    }
                )
        donateurs.sort(
            key=lambda item: (-item["disponible"], item["commerce_id"], item["stock"].pk)
        )

        niveaux = defaultdict(dict)
        for commerce_id, data in besoins.items():
            stock = stock_par_cle.get((commerce_id, produit_id))
            quantite = stock.quantite if stock else 0
            sorties = stock.sorties_30j if stock else 0
            priorite, jours = _priorite(quantite, sorties)
            data["stock"] = stock
            data["jours_couverture"] = jours
            niveaux[priorite][commerce_id] = data

        disponible_total = sum(item["disponible"] for item in donateurs)
        restant = disponible_total
        allocations = {}
        for niveau in sorted(niveaux):
            groupe = niveaux[niveau]
            allocation_groupe = _partager_equitable(groupe, restant)
            allocations.update(allocation_groupe)
            restant -= sum(allocation_groupe.values())
            if restant <= 0:
                break

        total_besoin = sum(item["besoin_demande"] for item in besoins.values())
        total_capacite = sum(item["besoin"] for item in besoins.values())
        total_attribue = sum(allocations.values())
        commerces = []
        for commerce_id, data in sorted(
            besoins.items(), key=lambda item: (item[1]["jours_couverture"] is None, item[1]["jours_couverture"] or 0, item[0])
        ):
            stock = data["stock"]
            commerce_obj = commerces_demandes[commerce_id]
            commerce_alloc = allocations.get(commerce_id, 0)
            reste_a_distribuer = commerce_alloc
            allocations_lignes = []
            for demande_ligne in data["lignes"]:
                quantite = min(demande_ligne["besoin"], reste_a_distribuer)
                if quantite:
                    allocations_lignes.append(
                        {"demande_ligne_id": demande_ligne["id"], "quantite": quantite}
                    )
                    reste_a_distribuer -= quantite
                if not reste_a_distribuer:
                    break
            commerces.append(
                {
                    "commerce_id": commerce_id,
                    "commerce_nom": commerce_obj.nom_boutique,
                    "zone": commerce_obj.zone.nom,
                    "gouvernorat": commerce_obj.zone.gouvernorat,
                    "besoin": data["besoin_demande"],
                    "besoin_capacite": data["besoin"],
                    "stock_actuel": stock.quantite if stock else 0,
                    "jours_couverture": data["jours_couverture"],
                    "quantite_attribuee": commerce_alloc,
                    "besoin_non_couvert": data["besoin_demande"] - commerce_alloc,
                    "lignes_demande": allocations_lignes,
                }
            )

        resultats.append(
            {
                "produit_id": produit.pk,
                "produit_nom": produit.nom,
                "stock_disponible": disponible_total,
                "besoin_total": total_besoin,
                "besoin_compatible_capacite": total_capacite,
                "quantite_attribuee": total_attribue,
                "besoin_non_couvert": total_besoin - total_attribue,
                "commerces": commerces,
            }
        )

    return {
        "periode_vente_jours": PERIODE_VENTES_JOURS,
        "regle_priorite": "Jours de couverture croissants, partage égal par palier entier.",
        "regle_stock_disponible": "Surplus au-dessus du seuil critique effectif.",
        "produits": resultats,
    }

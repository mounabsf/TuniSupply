from collections import defaultdict
from decimal import Decimal

from django.db.models import Case, Count, F, IntegerField, Max, Q, Sum, Value, When
from django.utils import timezone

from anomalies.models import Alerte, SignalementAnomalie, StatutSignalement, Urgence
from ressources.models import RessourceSubventionnee
from stocks.models import Stock

from .models import OperationLogistique, StatutOperation
from .serializers import OperationLogistiqueSerializer


RANG_URGENCE = {
    Urgence.FAIBLE: 1,
    Urgence.MOYENNE: 2,
    Urgence.ELEVEE: 3,
    Urgence.CRITIQUE: 4,
}

POINTS_URGENCE = {
    Urgence.FAIBLE: 10,
    Urgence.MOYENNE: 30,
    Urgence.ELEVEE: 60,
    Urgence.CRITIQUE: 100,
}
POINTS_PAR_RANG = {
    rang: POINTS_URGENCE[urgence]
    for urgence, rang in RANG_URGENCE.items()
}

STATUTS_OUVERTS = (StatutSignalement.NOUVEAU, StatutSignalement.EN_COURS)


def proposer_ordre_operations():
    operations = list(
        OperationLogistique.objects.filter(statut_livraison=StatutOperation.PLANIFIEE)
        .select_related("logisticien__profil", "centre_depart")
        .prefetch_related("ressources__centre", "zones_desservies")
    )
    zones_ids = {
        zone.pk
        for operation in operations
        for zone in operation.zones_desservies.all()
    }

    incidents_par_zone = {}
    if zones_ids:
        incidents_par_zone = {
            item["commerce__zone_id"]: item["nombre"]
            for item in SignalementAnomalie.objects.filter(
                commerce__zone_id__in=zones_ids,
                statut__in=STATUTS_OUVERTS,
            )
            .values("commerce__zone_id")
            .annotate(nombre=Count("id"))
        }

    urgences_par_zone = {}
    if zones_ids:
        rang_urgence = Case(
            When(niveau_urgence=Urgence.CRITIQUE, then=Value(RANG_URGENCE[Urgence.CRITIQUE])),
            When(niveau_urgence=Urgence.ELEVEE, then=Value(RANG_URGENCE[Urgence.ELEVEE])),
            When(niveau_urgence=Urgence.MOYENNE, then=Value(RANG_URGENCE[Urgence.MOYENNE])),
            default=Value(RANG_URGENCE[Urgence.FAIBLE]),
            output_field=IntegerField(),
        )
        urgences_par_zone = {
            item["zone_id"]: item["rang"]
            for item in Alerte.objects.filter(
                zone_id__in=zones_ids,
                signalements__statut__in=STATUTS_OUVERTS,
            )
            .annotate(rang=rang_urgence)
            .values("zone_id")
            .annotate(rang=Max("rang"))
        }

    stocks_par_zone = {}
    if zones_ids:
        stocks_par_zone = {
            item["commerce__zone_id"]: item
            for item in Stock.objects.filter(commerce__zone_id__in=zones_ids)
            .values("commerce__zone_id")
            .annotate(
                articles_critiques=Count(
                    "id",
                    filter=Q(quantite__lte=F("seuil_critique")),
                ),
                deficit_total=Sum(
                    F("seuil_critique") - F("quantite"),
                    filter=Q(quantite__lte=F("seuil_critique")),
                ),
            )
        }

    today = timezone.localdate()
    classement = []
    for operation in operations:
        zones = list(operation.zones_desservies.all())
        incidents = sum(incidents_par_zone.get(zone.pk, 0) for zone in zones)
        urgence = max(
            (
                urgences_par_zone.get(
                    zone.pk,
                    RANG_URGENCE[Urgence.FAIBLE] if incidents_par_zone.get(zone.pk, 0) else 0,
                )
                for zone in zones
            ),
            default=0,
        )
        score_incidents = sum(
            POINTS_PAR_RANG.get(
                urgences_par_zone.get(
                    zone.pk,
                    RANG_URGENCE[Urgence.FAIBLE] if incidents_par_zone.get(zone.pk, 0) else 0,
                ),
                0,
            ) * incidents_par_zone.get(zone.pk, 0)
            for zone in zones
        )
        articles_critiques = sum(
            stocks_par_zone.get(zone.pk, {}).get("articles_critiques", 0) or 0
            for zone in zones
        )
        deficit_total = sum(
            stocks_par_zone.get(zone.pk, {}).get("deficit_total") or 0
            for zone in zones
        )
        lots_utilisables = [
            lot
            for lot in operation.ressources.all()
            if lot.centre_id == operation.centre_depart_id
            and lot.conforme
            and lot.date_peremption >= today
            and lot.quantite_totale_lot > 0
        ]
        stocks_disponibles = defaultdict(lambda: Decimal("0"))
        for lot in lots_utilisables:
            stocks_disponibles[lot.type_ressource] += lot.quantite_totale_lot
        stocks_disponibles = [
            {"type_ressource": type_ressource, "quantite": quantite}
            for type_ressource, quantite in sorted(stocks_disponibles.items())
        ]
        stock_disponible = bool(stocks_disponibles)

        motifs = []
        if incidents:
            motifs.append(f"{incidents} incident(s) ouvert(s) dans les zones desservies")
        if articles_critiques:
            motifs.append(f"{articles_critiques} stock(s) sous le seuil critique")
        if not stock_disponible:
            motifs.append("aucun stock utilisable affecté à cette tournée")
        else:
            motifs.append(
                f"{len(lots_utilisables)} lot(s) utilisable(s) affecté(s)"
            )
        if not motifs:
            motifs.append("aucun incident ouvert ni stock critique détecté")

        classement.append({
            "operation": operation,
            "stock_disponible": stock_disponible,
            "stocks_disponibles": stocks_disponibles,
            "incidents_ouverts": incidents,
            "urgence_maximale": urgence,
            "articles_critiques": articles_critiques,
            "deficit_total": deficit_total,
            "score_incidents": score_incidents,
            "motifs": motifs,
        })

    classement.sort(
        key=lambda item: (
            -int(item["stock_disponible"]),
            -item["urgence_maximale"],
            -item["score_incidents"],
            -item["articles_critiques"],
            -item["deficit_total"],
            item["operation"].date_prevue,
            str(item["operation"].pk),
        )
    )

    serializer = OperationLogistiqueSerializer(
        [item["operation"] for item in classement],
        many=True,
    )
    resultats = []
    for data, item in zip(serializer.data, classement):
        resultats.append({
            **data,
            "rang_propose": len(resultats) + 1,
            "score_incidents": item["score_incidents"],
            "incidents_ouverts": item["incidents_ouverts"],
            "urgence_maximale": item["urgence_maximale"],
            "articles_critiques": item["articles_critiques"],
            "deficit_total": item["deficit_total"],
            "stock_disponible": item["stock_disponible"],
            "stocks_disponibles": item["stocks_disponibles"],
            "motifs": item["motifs"],
        })
    return resultats

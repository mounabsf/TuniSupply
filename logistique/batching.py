from collections import defaultdict
from datetime import timedelta

from django.db import transaction
from django.db.models import Count
from django.utils import timezone

from demandes.models import DemandeAllocation, StatutDemande, ZoneGeographique

from .models import (
    DEMANDES_MIN_PAR_OPERATION,
    OperationLogistique,
    StatutOperation,
)


STATUTS_OPERATION_OCCUPANTS = (
    StatutOperation.PLANIFIEE,
    StatutOperation.EN_COURS,
    StatutOperation.TERMINEE,
)


@transaction.atomic
def planifier_demandes_acceptees(now=None):
    maintenant = now or timezone.now()
    deja_planifiees = DemandeAllocation.objects.filter(
        operations_logistiques__statut_livraison__in=STATUTS_OPERATION_OCCUPANTS
    ).values("pk")
    demandes = list(
        DemandeAllocation.objects.filter(statut=StatutDemande.ACCEPTEE)
        .exclude(pk__in=deja_planifiees)
        .select_related("commerce__zone")
        .select_for_update()
        .order_by("commerce__zone_id", "pk")
    )

    par_zone = defaultdict(list)
    for demande in demandes:
        par_zone[demande.commerce.zone].append(demande)

    list(
        ZoneGeographique.objects.select_for_update()
        .filter(pk__in=[zone.pk for zone in par_zone])
        .order_by("pk")
    )

    operations = []
    for zone, demandes_zone in par_zone.items():
        restantes = list(demandes_zone)
        lots_incomplets = (
            OperationLogistique.objects.select_for_update()
            .filter(
                lot_auto_genere=True,
                statut_livraison=StatutOperation.PLANIFIEE,
                zones_desservies=zone,
            )
            .annotate(nombre_demandes=Count("demandes"))
            .filter(nombre_demandes__lt=DEMANDES_MIN_PAR_OPERATION)
            .order_by("date_prevue", "id_operation")
        )
        for operation in lots_incomplets:
            places_disponibles = DEMANDES_MIN_PAR_OPERATION - operation.demandes.count()
            a_ajouter = restantes[:places_disponibles]
            operation.demandes.add(*a_ajouter)
            restantes = restantes[places_disponibles:]
            if not restantes:
                break

        while restantes:
            demandes_operation = restantes[:DEMANDES_MIN_PAR_OPERATION]
            operation = OperationLogistique.objects.create(
                date_prevue=timezone.localdate(maintenant) + timedelta(days=1),
                itineraire_optimise=(
                    f"Livraison groupée — {zone.nom}, {zone.gouvernorat}"
                ),
                lot_auto_genere=True,
            )
            operation.zones_desservies.add(zone)
            operation.demandes.set(demandes_operation)
            operations.append(operation)
            restantes = restantes[DEMANDES_MIN_PAR_OPERATION:]

    return operations

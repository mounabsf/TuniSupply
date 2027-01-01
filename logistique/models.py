from collections import defaultdict
import uuid
from decimal import Decimal

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import MinValueValidator
from django.db import models, transaction
from django.db.models import Sum
from django.utils import timezone

from demandes.models import StatutDemande


DEMANDES_MIN_PAR_OPERATION = 3


class StatutOperation(models.TextChoices):
    PLANIFIEE = "PLANIFIEE", "Planifiée"
    EN_COURS = "EN_COURS", "En cours"
    TERMINEE = "TERMINEE", "Terminée"
    ANNULEE = "ANNULEE", "Annulée"


class OperationLogistique(models.Model):
    id_operation = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    date_prevue = models.DateField()
    lot_auto_genere = models.BooleanField(default=False)
    ordre_planifie = models.PositiveIntegerField(null=True, blank=True, db_index=True)
    logisticien = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="operations_logistiques",
        limit_choices_to={"profil__role": "LOGISTICIEN"},
    )
    centre_depart = models.ForeignKey(
        "ressources.CentreDistribution",
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="operations_logistiques",
    )
    ressources = models.ManyToManyField(
        "ressources.RessourceSubventionnee",
        blank=True,
        related_name="operations_logistiques",
    )
    zones_desservies = models.ManyToManyField(
        "demandes.ZoneGeographique",
        blank=True,
        related_name="operations_logistiques",
    )
    demandes = models.ManyToManyField(
        "demandes.DemandeAllocation",
        blank=True,
        related_name="operations_logistiques",
    )
    statut_livraison = models.CharField(
        max_length=10,
        choices=StatutOperation.choices,
        default=StatutOperation.PLANIFIEE,
    )
    itineraire_optimise = models.TextField()

    class Meta:
        ordering = ["date_prevue", "id_operation"]
        verbose_name = "opération logistique"
        verbose_name_plural = "opérations logistiques"

    def __str__(self):
        return f"Opération {self.id_operation} - {self.get_statut_livraison_display()}"

    @property
    def peut_modifier(self):
        return self.statut_livraison == StatutOperation.PLANIFIEE

    @property
    def peut_annuler(self):
        return self.statut_livraison == StatutOperation.PLANIFIEE

    @property
    def peut_demarrer(self):
        return (
            self.statut_livraison == StatutOperation.PLANIFIEE
            and self.demandes.count() >= DEMANDES_MIN_PAR_OPERATION
            and self.logisticien_id is not None
            and self.centre_depart_id is not None
            and self.ressources_sont_allouees
            and self.ressources_sont_utilisables
            and self.ressources_couvrent_demandes
        )

    @property
    def peut_terminer(self):
        if self.statut_livraison != StatutOperation.EN_COURS:
            return False
        demandes_livrees = all(
            demande.statut == StatutDemande.LIVREE
            for demande in self.demandes.all()
        )
        return (
            demandes_livrees
            and self.ressources_sont_allouees
            and self.ressources_sont_utilisables
            and self.ressources_couvrent_demandes
        )

    @property
    def ressources_sont_allouees(self):
        ressources_selectionnees = set(self.ressources.values_list("pk", flat=True))
        ressources_allouees = set(
            self.ressource_allocations.values_list("ressource_id", flat=True)
        )
        return ressources_selectionnees == ressources_allouees

    @property
    def ressources_sont_utilisables(self):
        allocations = list(self.ressource_allocations.select_related("ressource"))
        if not allocations:
            return True

        resource_ids = {allocation.ressource_id for allocation in allocations}
        quantites_reservees = dict(
            OperationRessource.objects.filter(
                ressource_id__in=resource_ids,
                consommee=False,
                operation__statut_livraison__in=[
                    StatutOperation.PLANIFIEE,
                    StatutOperation.EN_COURS,
                ],
            )
            .values("ressource_id")
            .annotate(total=Sum("quantite"))
            .values_list("ressource_id", "total")
        )
        aujourd_hui = timezone.localdate()
        return all(
            allocation.ressource.conforme
            and allocation.ressource.date_peremption >= aujourd_hui
            and allocation.ressource.quantite_totale_lot
            >= quantites_reservees.get(allocation.ressource_id, Decimal("0"))
            for allocation in allocations
        )

    @property
    def ressources_couvrent_demandes(self):
        quantites_demandees = defaultdict(lambda: Decimal("0"))
        for demande in self.demandes.prefetch_related("lignes__produit"):
            for ligne in demande.lignes.all():
                quantites_demandees[ligne.produit.nom] += ligne.quantite_accordee

        quantites_allouees = defaultdict(lambda: Decimal("0"))
        for allocation in self.ressource_allocations.select_related("ressource"):
            quantites_allouees[allocation.ressource.type_ressource] += allocation.quantite
        return all(
            quantites_allouees[type_ressource] >= quantite
            for type_ressource, quantite in quantites_demandees.items()
        )

    @transaction.atomic
    def terminer(self):
        operation = type(self).objects.select_for_update().get(pk=self.pk)
        if operation.statut_livraison != StatutOperation.EN_COURS:
            raise ValidationError("Seule une opération en cours peut être terminée.")
        if not operation.peut_terminer:
            raise ValidationError(
                "Les demandes doivent être livrées et les lots affectés doivent couvrir leurs quantités."
            )

        from ressources.models import RessourceSubventionnee

        allocations = operation.ressource_allocations.select_for_update().order_by("ressource_id")
        for allocation in allocations:
            lot = RessourceSubventionnee.objects.select_for_update().get(
                pk=allocation.ressource_id
            )
            autres_reservations = OperationRessource.objects.filter(
                ressource=lot,
                consommee=False,
                operation__statut_livraison__in=[
                    StatutOperation.PLANIFIEE,
                    StatutOperation.EN_COURS,
                ],
            ).exclude(operation=operation).aggregate(total=Sum("quantite"))["total"] or Decimal("0")
            if (
                not lot.conforme
                or lot.date_peremption < timezone.localdate()
                or lot.quantite_totale_lot - allocation.quantite < autres_reservations
            ):
                raise ValidationError(
                    f"Le lot {lot.id_lot} n'est plus conforme, est périmé ou ne couvre plus les réservations."
                )
            lot.quantite_totale_lot -= allocation.quantite
            lot.save(update_fields=["quantite_totale_lot"])
            allocation.consommee = True
            allocation.save(update_fields=["consommee"])

        operation.statut_livraison = StatutOperation.TERMINEE
        operation.ordre_planifie = None
        operation.save(update_fields=["statut_livraison", "ordre_planifie"])
        self.refresh_from_db()


class OperationRessource(models.Model):
    operation = models.ForeignKey(
        OperationLogistique,
        on_delete=models.CASCADE,
        related_name="ressource_allocations",
    )
    ressource = models.ForeignKey(
        "ressources.RessourceSubventionnee",
        on_delete=models.PROTECT,
        related_name="allocations_operations",
    )
    quantite = models.DecimalField(
        max_digits=12,
        decimal_places=2,
        validators=[MinValueValidator(Decimal("0.01"))],
    )
    consommee = models.BooleanField(default=False)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["operation", "ressource"],
                name="unique_operation_ressource_allocation",
            )
        ]

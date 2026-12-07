from collections import defaultdict
from decimal import Decimal

from rest_framework import serializers

from django.contrib.auth import get_user_model
from django.db.models import Sum
from django.utils import timezone

from comptes.models import Role
from demandes.models import DemandeAllocation, StatutDemande, ZoneGeographique
from ressources.models import CentreDistribution, RessourceSubventionnee
from .models import (
    DEMANDES_MIN_PAR_OPERATION,
    OperationLogistique,
    OperationRessource,
    StatutOperation,
)

User = get_user_model()


class LogisticienSerializer(serializers.ModelSerializer):
    nom = serializers.SerializerMethodField()
    depot_rattachement = serializers.CharField(source="profil.depot_rattachement", read_only=True)

    class Meta:
        model = User
        fields = ["id", "nom", "depot_rattachement"]

    def get_nom(self, user):
        return user.get_full_name() or user.get_username()


class OperationLogistiqueSerializer(serializers.ModelSerializer):
    id = serializers.UUIDField(source="id_operation", read_only=True)
    statut_label = serializers.CharField(source="get_statut_livraison_display", read_only=True)
    peut_modifier = serializers.BooleanField(read_only=True)
    peut_annuler = serializers.BooleanField(read_only=True)
    peut_demarrer = serializers.BooleanField(read_only=True)
    peut_terminer = serializers.BooleanField(read_only=True)
    demandes_minimum = serializers.SerializerMethodField()
    logisticien = serializers.PrimaryKeyRelatedField(
        queryset=User.objects.filter(profil__role=Role.LOGISTICIEN)
    )
    logisticien_nom = serializers.SerializerMethodField()
    depot_rattachement = serializers.SerializerMethodField()
    centre_depart = serializers.PrimaryKeyRelatedField(queryset=CentreDistribution.objects.all())
    centre_depart_nom = serializers.SerializerMethodField()
    ressources = serializers.PrimaryKeyRelatedField(
        queryset=RessourceSubventionnee.objects.all(),
        many=True,
        required=False,
    )
    quantites_ressources = serializers.DictField(
        child=serializers.DecimalField(
            max_digits=12,
            decimal_places=2,
            min_value=Decimal("0.01"),
        ),
        required=False,
        write_only=True,
    )
    ressources_detail = serializers.SerializerMethodField()
    zones_desservies = serializers.PrimaryKeyRelatedField(
        queryset=ZoneGeographique.objects.all(),
        many=True,
        required=True,
    )
    demandes = serializers.PrimaryKeyRelatedField(
        queryset=DemandeAllocation.objects.filter(statut=StatutDemande.ACCEPTEE),
        many=True,
        required=False,
        write_only=True,
    )
    zones_detail = serializers.SerializerMethodField()
    demandes_detail = serializers.SerializerMethodField()

    class Meta:
        model = OperationLogistique
        fields = [
            "id",
            "date_prevue",
            "ordre_planifie",
            "logisticien",
            "logisticien_nom",
            "depot_rattachement",
            "centre_depart",
            "centre_depart_nom",
            "ressources",
            "quantites_ressources",
            "ressources_detail",
            "zones_desservies",
            "zones_detail",
            "demandes",
            "demandes_detail",
            "demandes_minimum",
            "statut_livraison",
            "statut_label",
            "itineraire_optimise",
            "peut_modifier",
            "peut_annuler",
            "peut_demarrer",
            "peut_terminer",
        ]
        read_only_fields = ["ordre_planifie", "statut_livraison"]

    def get_logisticien_nom(self, operation):
        user = operation.logisticien
        if user is None:
            return ""
        return user.get_full_name() or user.get_username()

    def get_depot_rattachement(self, operation):
        user = operation.logisticien
        return user.profil.depot_rattachement if user else ""

    def get_demandes_minimum(self, operation):
        return DEMANDES_MIN_PAR_OPERATION

    def get_centre_depart_nom(self, operation):
        return operation.centre_depart.nom if operation.centre_depart else ""

    def get_ressources_detail(self, operation):
        allocations = {
            allocation.ressource_id: allocation
            for allocation in operation.ressource_allocations.all()
        }
        return [
            {
                "id": ressource.pk,
                "id_lot": ressource.id_lot,
                "type_ressource": ressource.type_ressource,
                "centre_nom": ressource.centre.nom,
                "quantite_reservee": (
                    str(allocations[ressource.pk].quantite)
                    if ressource.pk in allocations else None
                ),
                "consommee": (
                    allocations[ressource.pk].consommee
                    if ressource.pk in allocations else False
                ),
            }
            for ressource in operation.ressources.all()
        ]

    def get_zones_detail(self, operation):
        return [
            {"id": zone.pk, "nom": zone.nom, "gouvernorat": zone.gouvernorat}
            for zone in operation.zones_desservies.all()
        ]

    def get_demandes_detail(self, operation):
        return [
            {
                "id": demande.pk,
                "commerce_nom": demande.commerce.nom_boutique,
                "statut": demande.statut,
                "statut_label": demande.get_statut_display(),
                "lignes": [
                    {
                        "produit_nom": ligne.produit.nom,
                        "quantite": str(ligne.quantite_accordee),
                    }
                    for ligne in demande.lignes.all()
                ],
            }
            for demande in operation.demandes.all()
        ]

    def validate(self, attrs):
        centre = attrs.get("centre_depart", getattr(self.instance, "centre_depart", None))
        ressources_envoyees = "ressources" in attrs
        quantites_envoyees = "quantites_ressources" in attrs
        ressources = attrs.get("ressources")
        if not ressources_envoyees:
            ressources = self.instance.ressources.all() if self.instance else []
        if centre and any(ressource.centre_id != centre.pk for ressource in ressources):
            raise serializers.ValidationError({
                "ressources": "Toutes les ressources doivent appartenir au centre de départ."
            })

        if ressources_envoyees or quantites_envoyees:
            quantites = attrs.get("quantites_ressources", {})
            resource_ids = {str(ressource.pk) for ressource in ressources}
            if set(quantites) != resource_ids:
                raise serializers.ValidationError({
                    "quantites_ressources": (
                        "Indiquez une quantité positive pour chaque lot sélectionné, "
                        "sans quantité pour les lots non sélectionnés."
                    )
                })

            list(
                RessourceSubventionnee.objects.select_for_update()
                .filter(pk__in=[ressource.pk for ressource in ressources])
                .order_by("pk")
            )
            reservations = OperationRessource.objects.filter(
                ressource_id__in=[ressource.pk for ressource in ressources],
                operation__statut_livraison__in=[
                    StatutOperation.PLANIFIEE,
                    StatutOperation.EN_COURS,
                ],
                consommee=False,
            )
            if self.instance:
                reservations = reservations.exclude(operation=self.instance)
            reservees_par_lot = dict(
                reservations.values("ressource_id")
                .annotate(total=Sum("quantite"))
                .values_list("ressource_id", "total")
            )
            aujourd_hui = timezone.localdate()
            erreurs_quantites = []
            for ressource in ressources:
                quantite = quantites[str(ressource.pk)]
                disponible = ressource.quantite_totale_lot - reservees_par_lot.get(
                    ressource.pk, Decimal("0")
                )
                if not ressource.conforme or ressource.date_peremption < aujourd_hui:
                    erreurs_quantites.append(
                        f"{ressource.id_lot} : ce lot est périmé ou non conforme et ne peut pas être réservé."
                    )
                elif quantite > disponible:
                    erreurs_quantites.append(
                        f"{ressource.id_lot} : quantité supérieure au stock disponible ({disponible})."
                    )
            if erreurs_quantites:
                raise serializers.ValidationError({
                    "quantites_ressources": erreurs_quantites
                })

        demandes = attrs.get("demandes")
        if demandes is None:
            demandes = self.instance.demandes.all() if self.instance else []
        zones = attrs.get("zones_desservies")
        if zones is None:
            zones = self.instance.zones_desservies.all() if self.instance else []
        zones_selectionnees = {zone.pk for zone in zones}
        if any(demande.commerce.zone_id not in zones_selectionnees for demande in demandes):
            raise serializers.ValidationError({
                "zones_desservies": "Les zones des commerces sélectionnés doivent être desservies."
            })

        operations_actives = OperationLogistique.objects.filter(
            statut_livraison__in=[
                StatutOperation.PLANIFIEE,
                StatutOperation.EN_COURS,
                StatutOperation.TERMINEE,
            ],
            demandes__in=demandes,
        )
        if self.instance:
            operations_actives = operations_actives.exclude(pk=self.instance.pk)
        if operations_actives.exists():
            raise serializers.ValidationError({
                "demandes": "Une demande ne peut être affectée qu’à une seule opération active."
            })

        if ressources_envoyees or quantites_envoyees or "demandes" in attrs:
            if quantites_envoyees:
                quantites_pour_couverture = attrs["quantites_ressources"]
            elif self.instance:
                quantites_pour_couverture = {
                    str(allocation.ressource_id): allocation.quantite
                    for allocation in self.instance.ressource_allocations.all()
                }
            else:
                quantites_pour_couverture = {}
            quantites_par_type = defaultdict(lambda: Decimal("0"))
            for ressource in ressources:
                quantite = quantites_pour_couverture.get(str(ressource.pk), Decimal("0"))
                quantites_par_type[ressource.type_ressource] += quantite

            quantites_demandees = defaultdict(lambda: Decimal("0"))
            for demande in demandes:
                for ligne in demande.lignes.select_related("produit"):
                    quantites_demandees[ligne.produit.nom] += ligne.quantite_accordee
            insuffisances = [
                f"{type_ressource} : {quantite} demandée, "
                f"{quantites_par_type[type_ressource]} affectée."
                for type_ressource, quantite in quantites_demandees.items()
                if quantites_par_type[type_ressource] < quantite
            ]
            if insuffisances:
                raise serializers.ValidationError({
                    "quantites_ressources": insuffisances
                })
        return attrs

    def create(self, validated_data):
        quantites = validated_data.pop("quantites_ressources", {})
        operation = super().create(validated_data)
        if quantites:
            OperationRessource.objects.bulk_create([
                OperationRessource(
                    operation=operation,
                    ressource_id=int(ressource_id),
                    quantite=quantite,
                )
                for ressource_id, quantite in quantites.items()
            ])
        return operation

    def update(self, instance, validated_data):
        quantites = validated_data.pop("quantites_ressources", None)
        operation = super().update(instance, validated_data)
        if quantites is not None:
            operation.ressource_allocations.all().delete()
            OperationRessource.objects.bulk_create([
                OperationRessource(
                    operation=operation,
                    ressource_id=int(ressource_id),
                    quantite=quantite,
                )
                for ressource_id, quantite in quantites.items()
            ])
        return operation

from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from comptes.models import Profil, Role
from demandes.models import (
    Commerce,
    DemandeAllocation,
    LigneDemande,
    Produit,
    StatutDemande,
    ZoneGeographique,
)
from logistique.models import OperationLogistique, OperationRessource, StatutOperation
from ressources.models import CentreDistribution, RessourceSubventionnee
from stocks.models import Stock


class OperationResourceWorkflowTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.merchant = user_model.objects.create_user(
            username="resource-merchant",
            password="test-pass",
        )
        self.logistician = user_model.objects.create_user(
            username="resource-logistician",
            password="test-pass",
        )
        Profil.objects.update_or_create(
            user=self.merchant,
            defaults={"role": Role.COMMERCANT},
        )
        Profil.objects.update_or_create(
            user=self.logistician,
            defaults={"role": Role.LOGISTICIEN},
        )
        self.logistician = user_model.objects.get(pk=self.logistician.pk)
        self.zone = ZoneGeographique.objects.create(
            nom="Resource test zone",
            gouvernorat="Sfax",
        )
        self.commerce = Commerce.objects.create(
            commercant=self.merchant,
            nom_boutique="Resource test shop",
            zone=self.zone,
        )
        self.product = Produit.objects.create(
            nom="Farine",
            prix_unitaire_legal="1.000",
            plafond_ministere="100.00",
        )
        self.centre = CentreDistribution.objects.create(
            nom="Resource test center",
            capacite_stockage="1000.00",
        )
        self.lot = RessourceSubventionnee.objects.create(
            centre=self.centre,
            id_lot="RES-TEST-001",
            type_ressource=self.product.nom,
            quantite_totale_lot="10.00",
            prix_achat_etat="0.650",
            date_peremption=timezone.localdate() + timedelta(days=180),
        )
        self.client = APIClient()
        self.client.force_authenticate(self.logistician)

    def create_operation_payload(self, quantities=None, resources=None, demands=None):
        resources = [self.lot.pk] if resources is None else resources
        quantities = (
            {str(self.lot.pk): "5.00"} if quantities is None else quantities
        )
        return {
            "date_prevue": timezone.localdate().isoformat(),
            "itineraire_optimise": "Resource test route",
            "logisticien": self.logistician.pk,
            "centre_depart": self.centre.pk,
            "ressources": resources,
            "quantites_ressources": quantities,
            "zones_desservies": [self.zone.pk],
            "demandes": demands or [],
        }

    def create_accepted_demands(self, count=3):
        demands = []
        for _ in range(count):
            demande = DemandeAllocation.objects.create(
                commercant=self.merchant,
                commerce=self.commerce,
                statut=StatutDemande.ACCEPTEE,
            )
            LigneDemande.objects.create(
                demande=demande,
                produit=self.product,
                quantite_demandee="5.00",
                quantite_accordee="5.00",
            )
            demands.append(demande)
        return demands

    def test_merchants_only_receive_safe_per_center_availability(self):
        operation = OperationLogistique.objects.create(
            date_prevue=timezone.localdate(),
            logisticien=self.logistician,
            centre_depart=self.centre,
            itineraire_optimise="Availability reservation",
        )
        OperationRessource.objects.create(
            operation=operation,
            ressource=self.lot,
            quantite="4.00",
        )

        self.client.force_authenticate(self.merchant)
        response = self.client.get("/api/ressources/lots/disponibilite/")

        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data, [{
            "centre_id": self.centre.pk,
            "centre_nom": self.centre.nom,
            "type_ressource": self.product.nom,
            "quantite_disponible": Decimal("6.00"),
        }])
        self.assertEqual(self.client.get("/api/ressources/lots/").status_code, 403)
        self.assertEqual(self.client.get("/api/ressources/centres/").status_code, 403)
        self.assertEqual(self.client.get("/api/operations/").status_code, 403)

    def test_anonymous_users_cannot_read_resource_availability(self):
        self.client.force_authenticate(user=None)
        self.assertEqual(
            self.client.get("/api/ressources/lots/disponibilite/").status_code,
            401,
        )

    def test_delivery_confirmation_completes_operation_and_consumes_reserved_lot(self):
        demands = self.create_accepted_demands()
        self.lot.quantite_totale_lot = "20.00"
        self.lot.save(update_fields=["quantite_totale_lot"])
        response = self.client.post(
            "/api/operations/",
            self.create_operation_payload(
                quantities={str(self.lot.pk): "15.00"},
                demands=[demande.pk for demande in demands],
            ),
            format="json",
        )

        self.assertEqual(response.status_code, 201, response.data)
        operation = OperationLogistique.objects.get(pk=response.data["id"])
        self.assertTrue(operation.peut_demarrer)
        start = self.client.post(f"/api/operations/{operation.pk}/demarrer/")
        self.assertEqual(start.status_code, 200, start.data)

        self.client.force_authenticate(self.merchant)
        for demande in demands:
            delivery = self.client.post(
                f"/api/demandes/{demande.pk}/statut/",
                {"action": "cloturer"},
                format="json",
            )

        self.assertEqual(delivery.status_code, 200, delivery.data)
        operation.refresh_from_db()
        self.lot.refresh_from_db()
        allocation = OperationRessource.objects.get(operation=operation, ressource=self.lot)
        self.assertEqual(operation.statut_livraison, StatutOperation.TERMINEE)
        self.assertEqual(self.lot.quantite_totale_lot, Decimal("5.00"))
        self.assertTrue(allocation.consommee)
        self.assertEqual(
            Stock.objects.get(commerce=self.commerce, produit=self.product).quantite,
            Decimal("15.00"),
        )

    def test_failed_resource_consumption_rolls_back_shop_confirmation(self):
        demands = self.create_accepted_demands()
        self.lot.quantite_totale_lot = "20.00"
        self.lot.save(update_fields=["quantite_totale_lot"])
        response = self.client.post(
            "/api/operations/",
            self.create_operation_payload(
                quantities={str(self.lot.pk): "15.00"},
                demands=[demande.pk for demande in demands],
            ),
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        operation = OperationLogistique.objects.get(pk=response.data["id"])
        started = self.client.post(f"/api/operations/{operation.pk}/demarrer/")
        self.assertEqual(started.status_code, 200, started.data)
        RessourceSubventionnee.objects.filter(pk=self.lot.pk).update(conforme=False)
        self.client.force_authenticate(self.merchant)
        for demande in demands[:-1]:
            delivery = self.client.post(
                f"/api/demandes/{demande.pk}/statut/",
                {"action": "cloturer"},
                format="json",
            )
            self.assertEqual(delivery.status_code, 200, delivery.data)

        delivery = self.client.post(
            f"/api/demandes/{demands[-1].pk}/statut/",
            {"action": "cloturer"},
            format="json",
        )

        self.assertEqual(delivery.status_code, 400, delivery.data)
        demands[-1].refresh_from_db()
        operation.refresh_from_db()
        self.lot.refresh_from_db()
        allocation = OperationRessource.objects.get(operation=operation, ressource=self.lot)
        self.assertEqual(demands[-1].statut, StatutDemande.ACCEPTEE)
        self.assertEqual(operation.statut_livraison, StatutOperation.EN_COURS)
        self.assertEqual(self.lot.quantite_totale_lot, Decimal("20.00"))
        self.assertFalse(allocation.consommee)
        self.assertEqual(
            Stock.objects.get(commerce=self.commerce, produit=self.product).quantite,
            Decimal("10.00"),
        )

    def test_prepared_operation_requires_three_demands_before_starting(self):
        demands = self.create_accepted_demands()
        self.lot.quantite_totale_lot = "20.00"
        self.lot.save(update_fields=["quantite_totale_lot"])
        response = self.client.post(
            "/api/operations/",
            self.create_operation_payload(
                quantities={str(self.lot.pk): "15.00"},
                demands=[demande.pk for demande in demands[:2]],
            ),
            format="json",
        )

        self.assertEqual(response.status_code, 201, response.data)
        operation = OperationLogistique.objects.get(pk=response.data["id"])
        self.assertFalse(operation.peut_demarrer)
        start = self.client.post(f"/api/operations/{operation.pk}/demarrer/")
        self.assertEqual(start.status_code, 400)
        self.assertIn("3 demandes", start.data["detail"])

        operation.demandes.add(demands[2])
        self.assertTrue(operation.peut_demarrer)
        start = self.client.post(f"/api/operations/{operation.pk}/demarrer/")
        self.assertEqual(start.status_code, 200, start.data)

    def test_active_reservations_block_overallocation_and_cancellation_releases_stock(self):
        operation = OperationLogistique.objects.create(
            date_prevue=timezone.localdate(),
            logisticien=self.logistician,
            centre_depart=self.centre,
            itineraire_optimise="Existing reservation",
        )
        operation.ressources.add(self.lot)
        OperationRessource.objects.create(
            operation=operation,
            ressource=self.lot,
            quantite="7.00",
        )

        lots = self.client.get("/api/ressources/lots/")
        self.assertEqual(lots.status_code, 200)
        self.assertEqual(
            Decimal(str(next(item for item in lots.data if item["id"] == self.lot.pk)["quantite_disponible"])),
            Decimal("3.00"),
        )

        overallocated = self.client.post(
            "/api/operations/",
            self.create_operation_payload(quantities={str(self.lot.pk): "4.00"}),
            format="json",
        )
        self.assertEqual(overallocated.status_code, 400)
        self.assertIn("quantites_ressources", overallocated.data)

        cancelled = self.client.post(f"/api/operations/{operation.pk}/annuler/")
        self.assertEqual(cancelled.status_code, 200, cancelled.data)
        lots_after_cancellation = self.client.get("/api/ressources/lots/")
        self.assertEqual(
            Decimal(str(next(
                item for item in lots_after_cancellation.data
                if item["id"] == self.lot.pk
            )["quantite_disponible"])),
            Decimal("10.00"),
        )

    def test_expired_or_nonconforming_allocation_cannot_start(self):
        demands = self.create_accepted_demands()
        operation = OperationLogistique.objects.create(
            date_prevue=timezone.localdate(),
            logisticien=self.logistician,
            centre_depart=self.centre,
            itineraire_optimise="Invalid lot route",
        )
        operation.demandes.set(demands)
        operation.ressources.add(self.lot)
        OperationRessource.objects.create(
            operation=operation,
            ressource=self.lot,
            quantite="2.00",
        )
        self.lot.conforme = False
        self.lot.save(update_fields=["conforme"])

        self.assertFalse(operation.peut_demarrer)
        response = self.client.post(f"/api/operations/{operation.pk}/demarrer/")

        self.assertEqual(response.status_code, 400)
        self.assertIn("non conforme", response.data["detail"])

    def test_expired_or_nonconforming_lot_cannot_be_reserved(self):
        for updates in (
            {"conforme": False},
            {
                "conforme": True,
                "date_peremption": timezone.localdate() - timedelta(days=1),
            },
        ):
            RessourceSubventionnee.objects.filter(pk=self.lot.pk).update(**updates)
            response = self.client.post(
                "/api/operations/",
                self.create_operation_payload(quantities={str(self.lot.pk): "1.00"}),
                format="json",
            )

            self.assertEqual(response.status_code, 400, response.data)
            self.assertIn("quantites_ressources", response.data)
            self.assertFalse(OperationLogistique.objects.exists())

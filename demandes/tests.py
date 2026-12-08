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
from logistique.batching import planifier_demandes_acceptees
from logistique.models import OperationLogistique, OperationRessource, StatutOperation
from ressources.models import CentreDistribution, RessourceSubventionnee
from stocks.models import Stock


class DemandeApiSecurityAndDeliveryTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.merchant = user_model.objects.create_user(username="merchant", password="test-pass")
        self.other_merchant = user_model.objects.create_user(username="other", password="test-pass")
        self.wholesaler = user_model.objects.create_user(username="wholesaler", password="test-pass")
        self.logistician = user_model.objects.create_user(username="logistician", password="test-pass")
        Profil.objects.update_or_create(user=self.merchant, defaults={"role": Role.COMMERCANT})
        Profil.objects.update_or_create(user=self.other_merchant, defaults={"role": Role.COMMERCANT})
        Profil.objects.update_or_create(user=self.wholesaler, defaults={"role": Role.GROSSISTE})
        Profil.objects.update_or_create(
            user=self.logistician,
            defaults={"role": Role.LOGISTICIEN, "depot_rattachement": "Test depot"},
        )
        self.wholesaler = user_model.objects.get(pk=self.wholesaler.pk)
        self.logistician = user_model.objects.get(pk=self.logistician.pk)

        self.zone = ZoneGeographique.objects.create(nom="Test zone", gouvernorat="Test")
        self.commerce = Commerce.objects.create(
            commercant=self.merchant,
            nom_boutique="Merchant shop",
            zone=self.zone,
        )
        self.other_commerce = Commerce.objects.create(
            commercant=self.other_merchant,
            nom_boutique="Other shop",
            zone=self.zone,
        )
        self.product = Produit.objects.create(
            nom="Test product",
            prix_unitaire_legal="1.000",
            plafond_ministere="100.00",
        )
        self.centre = CentreDistribution.objects.create(
            nom="Test distribution center",
            capacite_stockage="1000.00",
        )
        self.ressource = RessourceSubventionnee.objects.create(
            centre=self.centre,
            id_lot="TEST-001",
            type_ressource=self.product.nom,
            quantite_totale_lot="100.00",
            prix_achat_etat="0.650",
            date_peremption=timezone.localdate() + timedelta(days=180),
        )
        self.client = APIClient()

    def allouer_ressource(self, operation, quantite):
        operation.ressources.add(self.ressource)
        OperationRessource.objects.create(
            operation=operation,
            ressource=self.ressource,
            quantite=quantite,
        )

    def test_api_requires_login_and_merchants_only_see_their_requests(self):
        own_request = DemandeAllocation.objects.create(
            commercant=self.merchant,
            commerce=self.commerce,
        )
        other_request = DemandeAllocation.objects.create(
            commercant=self.other_merchant,
            commerce=self.other_commerce,
        )

        self.assertEqual(self.client.get("/api/demandes/").status_code, 401)
        self.client.force_authenticate(self.merchant)
        response = self.client.get("/api/demandes/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual([item["id"] for item in response.data], [own_request.pk])
        self.assertEqual(
            self.client.get(f"/api/demandes/{other_request.pk}/").status_code,
            404,
        )

    def test_merchant_cannot_create_a_request_for_another_shop(self):
        self.client.force_authenticate(self.merchant)
        response = self.client.post(
            "/api/demandes/",
            {
                "commerce": self.other_commerce.pk,
                "lignes": [{"produit": self.product.pk, "quantite_demandee": "4.50"}],
            },
            format="json",
        )
        self.assertEqual(response.status_code, 403)
        self.assertFalse(DemandeAllocation.objects.exists())

    def test_merchant_can_create_only_for_own_commerce(self):
        self.client.force_authenticate(self.merchant)
        commerces = self.client.get("/api/commerces/")
        self.assertEqual(commerces.status_code, 200)
        self.assertEqual([item["id"] for item in commerces.data], [self.commerce.pk])

        response = self.client.post(
            "/api/demandes/",
            {
                "commerce": self.commerce.pk,
                "lignes": [{"produit": self.product.pk, "quantite_demandee": "4.50"}],
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201)
        self.assertEqual(
            DemandeAllocation.objects.get(pk=response.data["id"]).commercant_id,
            self.merchant.pk,
        )

    def test_confirmed_delivery_adds_approved_quantities_only_once(self):
        demande = DemandeAllocation.objects.create(
            commercant=self.merchant,
            commerce=self.commerce,
            statut=StatutDemande.ACCEPTEE,
        )
        ligne = LigneDemande.objects.create(
            demande=demande,
            produit=self.product,
            quantite_demandee="5.00",
            quantite_accordee="3.25",
        )
        operation = OperationLogistique.objects.create(
            date_prevue=timezone.localdate(),
            statut_livraison=StatutOperation.EN_COURS,
            itineraire_optimise="Test route",
        )
        operation.demandes.add(demande)
        self.allouer_ressource(operation, "3.25")
        self.client.force_authenticate(self.merchant)

        response = self.client.post(
            f"/api/demandes/{demande.pk}/statut/",
            {"action": "cloturer"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        stock = Stock.objects.get(commerce=self.commerce, produit=self.product)
        self.assertEqual(stock.quantite, Decimal("3.25"))
        ligne.refresh_from_db()
        self.assertEqual(ligne.quantite_accordee, Decimal("3.25"))
        operation.refresh_from_db()
        self.assertEqual(operation.statut_livraison, StatutOperation.TERMINEE)

        repeated = self.client.post(
            f"/api/demandes/{demande.pk}/statut/",
            {"action": "cloturer"},
            format="json",
        )
        self.assertEqual(repeated.status_code, 400)
        stock.refresh_from_db()
        self.assertEqual(stock.quantite, Decimal("3.25"))

    def test_merchant_cannot_confirm_delivery_before_request_is_accepted(self):
        demande = DemandeAllocation.objects.create(
            commercant=self.merchant,
            commerce=self.commerce,
        )
        LigneDemande.objects.create(
            demande=demande,
            produit=self.product,
            quantite_demandee="2.00",
        )
        self.client.force_authenticate(self.merchant)

        response = self.client.post(
            f"/api/demandes/{demande.pk}/statut/",
            {"action": "cloturer"},
            format="json",
        )
        self.assertEqual(response.status_code, 400)
        self.assertFalse(Stock.objects.exists())

    def test_wholesaler_cannot_confirm_delivery_for_an_accepted_request(self):
        demande = DemandeAllocation.objects.create(
            commercant=self.merchant,
            commerce=self.commerce,
            statut=StatutDemande.ACCEPTEE,
        )
        LigneDemande.objects.create(
            demande=demande,
            produit=self.product,
            quantite_demandee="2.00",
            quantite_accordee="2.00",
        )
        self.client.force_authenticate(self.wholesaler)

        response = self.client.post(
            f"/api/demandes/{demande.pk}/statut/",
            {"action": "cloturer"},
            format="json",
        )
        self.assertEqual(response.status_code, 403)
        self.assertFalse(Stock.objects.exists())

    def test_delivery_without_separate_allocation_uses_requested_quantity(self):
        demande = DemandeAllocation.objects.create(
            commercant=self.merchant,
            commerce=self.commerce,
        )
        LigneDemande.objects.create(
            demande=demande,
            produit=self.product,
            quantite_demandee="4.50",
        )
        self.client.force_authenticate(self.merchant)

        premature_delivery = self.client.post(
            f"/api/demandes/{demande.pk}/statut/",
            {"action": "cloturer"},
            format="json",
        )
        self.assertEqual(premature_delivery.status_code, 400)
        self.assertFalse(Stock.objects.exists())

        self.client.force_authenticate(self.wholesaler)
        accepted = self.client.post(
            f"/api/demandes/{demande.pk}/statut/",
            {"action": "accepter"},
            format="json",
        )
        self.assertEqual(accepted.status_code, 200)
        self.assertEqual(accepted.data["statut"], StatutDemande.ACCEPTEE)

        self.client.force_authenticate(self.merchant)
        operation = OperationLogistique.objects.create(
            date_prevue=timezone.localdate(),
            statut_livraison=StatutOperation.PLANIFIEE,
            itineraire_optimise="Test route",
        )
        operation.demandes.add(demande)
        self.allouer_ressource(operation, "4.50")
        awaiting_operation = self.client.post(
            f"/api/demandes/{demande.pk}/statut/",
            {"action": "cloturer"},
            format="json",
        )
        self.assertEqual(awaiting_operation.status_code, 400)
        self.assertFalse(Stock.objects.exists())

        operation.statut_livraison = StatutOperation.EN_COURS
        operation.save(update_fields=["statut_livraison"])
        response = self.client.post(
            f"/api/demandes/{demande.pk}/statut/",
            {"action": "cloturer"},
            format="json",
        )
        self.assertEqual(response.status_code, 200)
        stock = Stock.objects.get(commerce=self.commerce, produit=self.product)
        self.assertEqual(stock.quantite, Decimal("4.50"))
        operation.refresh_from_db()
        self.assertEqual(operation.statut_livraison, StatutOperation.TERMINEE)

    def test_running_operation_waits_for_each_shop_to_confirm(self):
        requests = []
        for owner, commerce in (
            (self.merchant, self.commerce),
            (self.other_merchant, self.other_commerce),
        ):
            demande = DemandeAllocation.objects.create(
                commercant=owner,
                commerce=commerce,
                statut=StatutDemande.ACCEPTEE,
            )
            LigneDemande.objects.create(
                demande=demande,
                produit=self.product,
                quantite_demandee="2.00",
                quantite_accordee="2.00",
            )
            requests.append((owner, demande))

        operation = OperationLogistique.objects.create(
            date_prevue=timezone.localdate(),
            statut_livraison=StatutOperation.EN_COURS,
            itineraire_optimise="Test route",
        )
        operation.demandes.add(*(demande for _, demande in requests))
        self.allouer_ressource(operation, "4.00")

        for index, (owner, demande) in enumerate(requests):
            self.client.force_authenticate(owner)
            response = self.client.post(
                f"/api/demandes/{demande.pk}/statut/",
                {"action": "cloturer"},
                format="json",
            )

            self.assertEqual(response.status_code, 200)
            operation.refresh_from_db()
            expected_status = (
                StatutOperation.EN_COURS if index == 0 else StatutOperation.TERMINEE
            )
            self.assertEqual(operation.statut_livraison, expected_status)
            self.client.force_authenticate(self.logistician)
            operation_details = self.client.get(f"/api/operations/{operation.pk}/")
            self.assertEqual(operation_details.status_code, 200)
            demand_details = {
                item["id"]: item for item in operation_details.data["demandes_detail"]
            }
            self.assertEqual(
                demand_details[demande.pk]["commerce_nom"],
                demande.commerce.nom_boutique,
            )
            self.assertEqual(demand_details[demande.pk]["statut"], StatutDemande.LIVREE)

    def test_operation_cannot_be_terminated_with_unconfirmed_shop_demands(self):
        demande = DemandeAllocation.objects.create(
            commercant=self.merchant,
            commerce=self.commerce,
            statut=StatutDemande.ACCEPTEE,
        )
        operation = OperationLogistique.objects.create(
            date_prevue=timezone.localdate(),
            statut_livraison=StatutOperation.EN_COURS,
            itineraire_optimise="Test route",
        )
        operation.demandes.add(demande)

        self.client.force_authenticate(self.logistician)
        response = self.client.post(f"/api/operations/{operation.pk}/terminer/")

        self.assertEqual(response.status_code, 400)
        operation.refresh_from_db()
        self.assertEqual(operation.statut_livraison, StatutOperation.EN_COURS)
        self.assertFalse(operation.peut_terminer)

    def test_operation_without_shop_demands_can_be_terminated_manually(self):
        operation = OperationLogistique.objects.create(
            date_prevue=timezone.localdate(),
            statut_livraison=StatutOperation.EN_COURS,
            itineraire_optimise="Manual route",
        )

        self.client.force_authenticate(self.logistician)
        response = self.client.post(f"/api/operations/{operation.pk}/terminer/")

        self.assertEqual(response.status_code, 200)
        operation.refresh_from_db()
        self.assertEqual(operation.statut_livraison, StatutOperation.TERMINEE)

    def test_manual_operation_can_select_accepted_shop_demands(self):
        self.client.force_authenticate(self.logistician)
        demande = DemandeAllocation.objects.create(
            commercant=self.merchant,
            commerce=self.commerce,
            statut=StatutDemande.ACCEPTEE,
        )
        LigneDemande.objects.create(
            demande=demande,
            produit=self.product,
            quantite_demandee="3.00",
            quantite_accordee="3.00",
        )

        response = self.client.post(
            "/api/operations/",
            {
                "date_prevue": timezone.localdate().isoformat(),
                "itineraire_optimise": "Manual route for merchant shop",
                "logisticien": self.logistician.pk,
                "centre_depart": self.centre.pk,
                "ressources": [self.ressource.pk],
                "quantites_ressources": {str(self.ressource.pk): "3.00"},
                "zones_desservies": [self.zone.pk],
                "demandes": [demande.pk],
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201, response.data)
        operation = OperationLogistique.objects.get(pk=response.data["id"])
        self.assertEqual(list(operation.demandes.all()), [demande])
        self.assertEqual(response.data["demandes_detail"][0]["commerce_nom"], self.commerce.nom_boutique)

    def test_manual_operation_choices_include_only_unassigned_accepted_demands(self):
        self.client.force_authenticate(self.logistician)
        assigned = DemandeAllocation.objects.create(
            commercant=self.merchant,
            commerce=self.commerce,
            statut=StatutDemande.ACCEPTEE,
        )
        available = DemandeAllocation.objects.create(
            commercant=self.other_merchant,
            commerce=self.other_commerce,
            statut=StatutDemande.ACCEPTEE,
        )
        pending = DemandeAllocation.objects.create(
            commercant=self.merchant,
            commerce=self.commerce,
            statut=StatutDemande.EN_ATTENTE,
        )
        operation = OperationLogistique.objects.create(
            date_prevue=timezone.localdate(),
            statut_livraison=StatutOperation.PLANIFIEE,
            itineraire_optimise="Existing manual route",
        )
        operation.demandes.add(assigned)

        response = self.client.get("/api/operations/demandes-disponibles/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual([item["id"] for item in response.data], [available.pk])

        edit_response = self.client.get(
            f"/api/operations/demandes-disponibles/?operation={operation.pk}"
        )
        self.assertEqual(edit_response.status_code, 200)
        self.assertEqual(
            {item["id"] for item in edit_response.data},
            {assigned.pk, available.pk},
        )
        self.assertNotIn(pending.pk, {item["id"] for item in edit_response.data})

        duplicate_assignment = self.client.post(
            "/api/operations/",
            {
                "date_prevue": timezone.localdate().isoformat(),
                "itineraire_optimise": "Duplicate assignment",
                "logisticien": self.logistician.pk,
                "centre_depart": self.centre.pk,
                "ressources": [],
                "zones_desservies": [self.zone.pk],
                "demandes": [assigned.pk],
            },
            format="json",
        )
        self.assertEqual(duplicate_assignment.status_code, 400)

    def test_operation_update_can_remove_a_cancelled_demand(self):
        self.client.force_authenticate(self.logistician)
        demande = DemandeAllocation.objects.create(
            commercant=self.merchant,
            commerce=self.commerce,
            statut=StatutDemande.ANNULEE,
        )
        operation = OperationLogistique.objects.create(
            date_prevue=timezone.localdate(),
            logisticien=self.logistician,
            centre_depart=self.centre,
            itineraire_optimise="Existing route",
        )
        operation.zones_desservies.add(self.zone)
        operation.demandes.add(demande)

        response = self.client.put(
            f"/api/operations/{operation.pk}/",
            {
                "date_prevue": timezone.localdate().isoformat(),
                "itineraire_optimise": "Updated route",
                "logisticien": self.logistician.pk,
                "centre_depart": self.centre.pk,
                "ressources": [],
                "quantites_ressources": {},
                "zones_desservies": [self.zone.pk],
                "demandes": [],
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200, response.data)
        self.assertFalse(operation.demandes.exists())

    def test_stock_affectation_is_prioritized_and_applied_proportionally(self):
        self.ressource.quantite_totale_lot = Decimal("6.00")
        self.ressource.save(update_fields=["quantite_totale_lot"])

        prioritaire = DemandeAllocation.objects.create(
            commercant=self.merchant,
            commerce=self.commerce,
            score_legitime=Decimal("90.00"),
        )
        LigneDemande.objects.create(
            demande=prioritaire,
            produit=self.product,
            quantite_demandee=Decimal("4.00"),
        )
        autre = DemandeAllocation.objects.create(
            commercant=self.other_merchant,
            commerce=self.other_commerce,
            score_legitime=Decimal("50.00"),
        )
        LigneDemande.objects.create(
            demande=autre,
            produit=self.product,
            quantite_demandee=Decimal("8.00"),
        )

        self.client.force_authenticate(self.wholesaler)
        preview = self.client.get("/api/affectation-stocks/")
        self.assertEqual(preview.status_code, 200)
        by_request = {
            item["demande_id"]: item for item in preview.data["affectations"]
        }
        self.assertEqual(
            Decimal(by_request[prioritaire.pk]["lignes"][0]["quantite_accordee"]),
            Decimal("2.00"),
        )
        self.assertEqual(
            Decimal(by_request[autre.pk]["lignes"][0]["quantite_accordee"]),
            Decimal("4.00"),
        )

        applied = self.client.post("/api/affectation-stocks/", {}, format="json")
        self.assertEqual(applied.status_code, 200)
        prioritaire.refresh_from_db()
        autre.refresh_from_db()
        self.assertEqual(prioritaire.statut, StatutDemande.ACCEPTEE)
        self.assertEqual(autre.statut, StatutDemande.ACCEPTEE)
        self.assertEqual(
            prioritaire.lignes.get().quantite_accordee,
            Decimal("2.00"),
        )
        self.assertEqual(
            autre.lignes.get().quantite_accordee,
            Decimal("4.00"),
        )

    def test_accepted_requests_fill_one_operation_before_another_is_created(self):
        requests = []
        for index in range(3):
            demande = DemandeAllocation.objects.create(
                commercant=self.merchant,
                commerce=self.commerce if index < 2 else self.other_commerce,
            )
            LigneDemande.objects.create(
                demande=demande,
                produit=self.product,
                quantite_demandee="2.00",
            )
            requests.append(demande)

        self.client.force_authenticate(self.wholesaler)
        operation = None
        for index, demande in enumerate(requests):
            response = self.client.post(
                f"/api/demandes/{demande.pk}/statut/",
                {"action": "accepter"},
                format="json",
            )
            self.assertEqual(response.status_code, 200)
            self.assertEqual(len(response.data["operations_creees"]), 1 if index == 0 else 0)
            self.assertEqual(response.data["operation_demande_nombre"], index + 1)
            if index == 0:
                operation = OperationLogistique.objects.get()
                self.assertFalse(operation.peut_demarrer)
                self.client.force_authenticate(self.logistician)
                start = self.client.post(f"/api/operations/{operation.pk}/demarrer/")
                self.assertEqual(start.status_code, 400)
                self.assertIn("3 demandes", start.data["detail"])
                self.client.force_authenticate(self.wholesaler)

        self.assertEqual(OperationLogistique.objects.count(), 1)
        operation.refresh_from_db()
        self.assertEqual(operation.demandes.count(), 3)
        self.assertEqual(operation.zones_desservies.get(), self.zone)
        self.assertIsNone(operation.centre_depart)
        self.assertIsNone(operation.logisticien)

    def test_old_accepted_request_also_creates_an_incomplete_operation(self):
        demande = DemandeAllocation.objects.create(
            commercant=self.merchant,
            commerce=self.commerce,
            statut=StatutDemande.ACCEPTEE,
            date_acceptation=timezone.now() - timedelta(hours=25),
        )
        LigneDemande.objects.create(
            demande=demande,
            produit=self.product,
            quantite_demandee="2.00",
            quantite_accordee="2.00",
        )

        operations = planifier_demandes_acceptees()

        self.assertEqual(len(operations), 1)
        self.assertEqual(list(operations[0].demandes.all()), [demande])
        self.assertFalse(operations[0].peut_demarrer)

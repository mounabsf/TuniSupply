from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from comptes.models import Role
from demandes.models import (
    Commerce,
    DemandeAllocation,
    LigneDemande,
    Produit,
    StatutDemande,
    ZoneGeographique,
)
from demandes.serializers import DemandeSerializer

from .models import MouvementStock, Stock

User = get_user_model()


def client_connecte(user):
    client = APIClient(enforce_csrf_checks=True)
    client.force_login(user)
    client.get("/api/auth/session/")
    client.credentials(HTTP_X_CSRFTOKEN=client.cookies["csrftoken"].value)
    return client


class StocksApiTests(TestCase):
    def setUp(self):
        self.marchand = User.objects.create_user("marchand-stock", password="test-pass-123")
        self.autre_marchand = User.objects.create_user(
            "autre-marchand-stock", password="test-pass-123"
        )
        self.zone = ZoneGeographique.objects.create(nom="Tunis", gouvernorat="Tunis")
        self.commerce = Commerce.objects.create(
            commercant=self.marchand, nom_boutique="Hanout 1", zone=self.zone
        )
        self.autre_commerce = Commerce.objects.create(
            commercant=self.autre_marchand, nom_boutique="Hanout 2", zone=self.zone
        )
        self.produit = Produit.objects.create(
            nom="Huile", prix_unitaire_legal="4.500"
        )
        self.client = client_connecte(self.marchand)

    def stock_data(self, **overrides):
        data = {
            "commerce": self.commerce.pk,
            "produit": self.produit.pk,
            "quantite": 8,
            "seuil_critique": 5,
        }
        data.update(overrides)
        return data

    def test_create_stock_and_mark_critical_threshold(self):
        response = self.client.post(
            "/api/stocks/",
            self.stock_data(quantite=5),
            format="json",
        )

        self.assertEqual(response.status_code, 201, response.content)
        self.assertTrue(response.data["est_critique"])
        self.assertEqual(
            Stock.objects.get(pk=response.data["id"]).quantite,
            5,
        )
        duplicate = self.client.post(
            "/api/stocks/",
            self.stock_data(),
            format="json",
        )
        self.assertEqual(duplicate.status_code, 400)
        self.assertIn("déjà enregistré", duplicate.data["non_field_errors"][0])

    def test_get_stocks_filters_by_commerce_and_owner(self):
        owned_stock = Stock.objects.create(
            commerce=self.commerce,
            produit=self.produit,
            quantite=8,
            seuil_critique=5,
        )
        other_product = Produit.objects.create(
            nom="Sucre", prix_unitaire_legal="2.000"
        )
        Stock.objects.create(
            commerce=self.autre_commerce,
            produit=other_product,
            quantite=3,
            seuil_critique=4,
        )

        response = self.client.get(f"/api/stocks/?commerce={self.commerce.pk}")

        self.assertEqual(response.status_code, 200)
        self.assertEqual([item["id"] for item in response.data], [owned_stock.pk])
        self.assertEqual(
            [item["id"] for item in self.client.get("/api/stocks/").data],
            [owned_stock.pk],
        )
        self.assertEqual(
            self.client.get("/api/stocks/?commerce=invalid").status_code,
            400,
        )

    def test_put_updates_stock_and_missing_stock_returns_404(self):
        stock = Stock.objects.create(
            commerce=self.commerce,
            produit=self.produit,
            quantite=8,
            seuil_critique=5,
        )

        response = self.client.put(
            f"/api/stocks/{stock.pk}/",
            self.stock_data(quantite=3, seuil_critique=4),
            format="json",
        )

        self.assertEqual(response.status_code, 200, response.content)
        self.assertTrue(response.data["est_critique"])
        stock.refresh_from_db()
        self.assertEqual(stock.quantite, 3)
        self.assertEqual(stock.seuil_critique, 4)
        self.assertEqual(self.client.put("/api/stocks/99999/", {}).status_code, 404)

    def test_delete_archives_stock_without_deleting_product_or_history(self):
        stock = Stock.objects.create(
            commerce=self.commerce,
            produit=self.produit,
            quantite=8,
            seuil_critique=5,
        )

        response = self.client.delete(f"/api/stocks/{stock.pk}/")

        self.assertEqual(response.status_code, 204)
        stock.refresh_from_db()
        self.assertFalse(stock.actif)
        self.assertEqual(self.client.get("/api/stocks/").data, [])
        self.assertTrue(Produit.objects.filter(pk=self.produit.pk).exists())

    def test_required_and_nonnegative_fields_are_validated(self):
        missing_fields = self.client.post(
            "/api/stocks/",
            {"commerce": self.commerce.pk},
            format="json",
        )
        negative_quantity = self.client.post(
            "/api/stocks/",
            self.stock_data(quantite=-1),
            format="json",
        )
        negative_threshold = self.client.post(
            "/api/stocks/",
            self.stock_data(seuil_critique=-1),
            format="json",
        )

        self.assertEqual(missing_fields.status_code, 400)
        self.assertEqual(negative_quantity.status_code, 400)
        self.assertEqual(negative_threshold.status_code, 400)

    def test_commerce_owner_and_authentication_are_enforced(self):
        other_commerce_response = self.client.post(
            "/api/stocks/",
            self.stock_data(commerce=self.autre_commerce.pk),
            format="json",
        )
        anonymous_response = APIClient().get("/api/stocks/")
        other_stock = Stock.objects.create(
            commerce=self.autre_commerce,
            produit=self.produit,
            quantite=7,
            seuil_critique=2,
        )
        other_stock_url = f"/api/stocks/{other_stock.pk}/"

        self.assertEqual(other_commerce_response.status_code, 403)
        self.assertEqual(anonymous_response.status_code, 401)
        self.assertEqual(self.client.get(other_stock_url).status_code, 404)
        self.assertEqual(
            self.client.put(
                other_stock_url,
                self.stock_data(commerce=self.autre_commerce.pk),
                format="json",
            ).status_code,
            404,
        )
        self.assertEqual(self.client.delete(other_stock_url).status_code, 404)

    def test_inspector_can_read_but_cannot_write_stock(self):
        inspector = User.objects.create_user("inspecteur-stock", password="test-pass-123")
        inspector.profil.role = Role.INSPECTEUR
        inspector.profil.save(update_fields=["role"])
        client = client_connecte(inspector)
        stock = Stock.objects.create(
            commerce=self.commerce,
            produit=self.produit,
            quantite=8,
            seuil_critique=5,
        )
        stock_url = f"/api/stocks/{stock.pk}/"

        self.assertEqual(client.get("/api/stocks/").status_code, 200)
        self.assertEqual(
            client.post("/api/stocks/", self.stock_data(), format="json").status_code,
            403,
        )
        self.assertEqual(
            client.put(stock_url, self.stock_data(), format="json").status_code,
            403,
        )
        self.assertEqual(
            client.patch(stock_url, {"quantite": 2}, format="json").status_code,
            403,
        )
        self.assertEqual(client.delete(stock_url).status_code, 403)
        stock.refresh_from_db()
        self.assertEqual(stock.quantite, 8)

    def test_region_filter_and_sales_coverage_are_returned(self):
        autre_zone = ZoneGeographique.objects.create(
            nom="Sfax centre", gouvernorat="Sfax"
        )
        commerce_sfax = Commerce.objects.create(
            commercant=self.autre_marchand,
            nom_boutique="Hanout Sfax",
            zone=autre_zone,
        )
        stock = Stock.objects.create(
            commerce=commerce_sfax,
            produit=self.produit,
            quantite=12,
            seuil_critique=2,
        )
        admin = User.objects.create_user(
            "admin-stock-region", password="test-pass-123", is_staff=True
        )
        client = client_connecte(admin)
        movement = client.post(
            "/api/stocks/mouvements/",
            {
                "commerce": commerce_sfax.pk,
                "produit": self.produit.pk,
                "type_mouvement": "VENTE",
                "quantite": 6,
            },
            format="json",
        )
        response = client.get("/api/stocks/?gouvernorat=Sfax")

        self.assertEqual(movement.status_code, 201, movement.content)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]["id"], stock.pk)
        self.assertEqual(response.data[0]["sorties_30j"], 6)
        self.assertEqual(response.data[0]["rythme_vente_moyen"], 0.2)
        self.assertEqual(response.data[0]["jours_avant_epuisement"], 30)

    def test_daily_inventory_updates_stock_and_records_the_difference(self):
        stock = Stock.objects.create(
            commerce=self.commerce,
            produit=self.produit,
            quantite=8,
            seuil_critique=3,
        )

        response = self.client.post(
            "/api/stocks/inventaires/",
            {
                "commerce": self.commerce.pk,
                "lignes": [{"produit": self.produit.pk, "quantite_comptee": 5}],
            },
            format="json",
        )

        self.assertEqual(response.status_code, 201, response.content)
        stock.refresh_from_db()
        self.assertEqual(stock.quantite, 5)
        self.assertEqual(response.data["lignes"][0]["ecart"], -3)
        movement = stock.mouvements.get()
        self.assertEqual(movement.type_mouvement, "AJUSTEMENT")
        self.assertEqual(movement.quantite, -3)

    def test_admin_can_update_product_alert_and_national_shortage(self):
        admin = User.objects.create_user(
            "admin-stock-settings", password="test-pass-123", is_staff=True
        )
        client = client_connecte(admin)
        stock = Stock.objects.create(
            commerce=self.commerce,
            produit=self.produit,
            quantite=5,
            seuil_critique=2,
        )

        response = client.patch(
            f"/api/stocks/produits/{self.produit.pk}/",
            {
                "seuil_alerte": 6,
                "indisponible_national": True,
                "motif_rupture": "Rupture fournisseur",
            },
            format="json",
        )

        self.assertEqual(response.status_code, 200, response.content)
        self.produit.refresh_from_db()
        self.assertEqual(self.produit.seuil_alerte, 6)
        self.assertTrue(self.produit.indisponible_national)
        self.assertIsNotNone(self.produit.rupture_modifiee_le)
        stock_data = client.get(f"/api/stocks/{stock.pk}/").data
        self.assertEqual(stock_data["seuil_critique_effectif"], 6)
        self.assertTrue(stock_data["est_critique"])
        creation = client.post(
            "/api/stocks/",
            self.stock_data(),
            format="json",
        )
        self.assertEqual(creation.status_code, 400)

    def test_national_shortage_blocks_new_requests_but_not_existing_request_edits(self):
        self.produit.indisponible_national = True
        self.produit.motif_rupture = "Rupture nationale"
        self.produit.save(update_fields=["indisponible_national", "motif_rupture"])
        payload = {
            "commerce": self.commerce.pk,
            "lignes": [
                {"produit": self.produit.pk, "quantite_demandee": "2.00"}
            ],
        }

        nouvelle_demande = DemandeSerializer(data=payload)
        self.assertFalse(nouvelle_demande.is_valid())
        self.assertIn("indisponible", str(nouvelle_demande.errors))

        demande = DemandeAllocation.objects.create(
            commercant=self.marchand, commerce=self.commerce
        )
        LigneDemande.objects.create(
            demande=demande,
            produit=self.produit,
            quantite_demandee=2,
        )
        modification = DemandeSerializer(instance=demande, data=payload)

        self.assertTrue(modification.is_valid(), modification.errors)

    def test_allocation_preserves_threshold_and_accepts_fulfilled_request(self):
        admin = User.objects.create_user(
            "admin-stock-allocation", password="test-pass-123", is_staff=True
        )
        admin_client = client_connecte(admin)
        stock_source = Stock.objects.create(
            commerce=self.autre_commerce,
            produit=self.produit,
            quantite=10,
            seuil_critique=3,
        )
        Stock.objects.create(
            commerce=self.commerce,
            produit=self.produit,
            quantite=0,
            seuil_critique=2,
        )
        demande = DemandeAllocation.objects.create(
            commercant=self.marchand,
            commerce=self.commerce,
            statut=StatutDemande.EN_ATTENTE,
        )
        ligne = LigneDemande.objects.create(
            demande=demande,
            produit=self.produit,
            quantite_demandee=5,
        )

        preview = admin_client.get("/api/stocks/affectations/apercu/")
        applied = admin_client.post(
            "/api/stocks/affectations/appliquer/",
            {},
            format="json",
        )

        self.assertEqual(preview.status_code, 200)
        self.assertEqual(preview.data["produits"][0]["quantite_attribuee"], 5)
        self.assertEqual(applied.status_code, 201, applied.content)
        stock_source.refresh_from_db()
        ligne.refresh_from_db()
        demande.refresh_from_db()
        self.assertEqual(stock_source.quantite, 5)
        self.assertEqual(ligne.quantite_accordee, 5)
        self.assertEqual(demande.statut, StatutDemande.ACCEPTEE)
        self.assertEqual(applied.data["produits"][0]["commerces"][0]["quantite_attribuee"], 5)

    def test_allocation_shares_equal_priority_and_respects_capacity(self):
        admin = User.objects.create_user(
            "admin-stock-fairness", password="test-pass-123", is_staff=True
        )
        client = client_connecte(admin)
        commerce_second = Commerce.objects.create(
            commercant=self.marchand,
            nom_boutique="Hanout 1 bis",
            zone=self.zone,
        )
        Stock.objects.create(
            commerce=self.autre_commerce,
            produit=self.produit,
            quantite=5,
            seuil_critique=1,
        )
        Stock.objects.create(
            commerce=self.commerce,
            produit=self.produit,
            quantite=0,
            seuil_critique=0,
            capacite_max=2,
        )
        Stock.objects.create(
            commerce=commerce_second,
            produit=self.produit,
            quantite=0,
            seuil_critique=0,
        )
        demandes = []
        for commerce in (self.commerce, commerce_second):
            demande = DemandeAllocation.objects.create(
                commercant=self.marchand,
                commerce=commerce,
                statut=StatutDemande.EN_ATTENTE,
            )
            demandes.append(
                LigneDemande.objects.create(
                    demande=demande,
                    produit=self.produit,
                    quantite_demandee=5,
                )
            )

        response = client.get("/api/stocks/affectations/apercu/")
        shops = response.data["produits"][0]["commerces"]
        resultats = {shop["commerce_id"]: shop for shop in shops}

        self.assertEqual(response.status_code, 200)
        self.assertEqual(resultats[self.commerce.pk]["quantite_attribuee"], 2)
        self.assertEqual(resultats[commerce_second.pk]["quantite_attribuee"], 2)
        self.assertEqual(resultats[self.commerce.pk]["besoin_non_couvert"], 3)

    def test_allocation_prioritizes_urgent_store_and_keeps_uncovered_demand_pending(self):
        admin = User.objects.create_user(
            "admin-stock-priority", password="test-pass-123", is_staff=True
        )
        client = client_connecte(admin)
        other_receiver = Commerce.objects.create(
            commercant=self.marchand,
            nom_boutique="Hanout 1 prioritaire",
            zone=self.zone,
        )
        Stock.objects.create(
            commerce=self.autre_commerce,
            produit=self.produit,
            quantite=4,
            seuil_critique=1,
        )
        Stock.objects.create(
            commerce=self.commerce,
            produit=self.produit,
            quantite=0,
            seuil_critique=0,
        )
        Stock.objects.create(
            commerce=other_receiver,
            produit=self.produit,
            quantite=3,
            seuil_critique=3,
        )
        demande_urgente = DemandeAllocation.objects.create(
            commercant=self.marchand, commerce=self.commerce
        )
        ligne_urgente = LigneDemande.objects.create(
            demande=demande_urgente,
            produit=self.produit,
            quantite_demandee=5,
        )
        demande_moins_urgente = DemandeAllocation.objects.create(
            commercant=self.marchand, commerce=other_receiver
        )
        ligne_moins_urgente = LigneDemande.objects.create(
            demande=demande_moins_urgente,
            produit=self.produit,
            quantite_demandee=5,
        )

        response = client.post(
            "/api/stocks/affectations/appliquer/", {}, format="json"
        )

        self.assertEqual(response.status_code, 201, response.content)
        ligne_urgente.refresh_from_db()
        ligne_moins_urgente.refresh_from_db()
        demande_urgente.refresh_from_db()
        demande_moins_urgente.refresh_from_db()
        self.assertEqual(ligne_urgente.quantite_accordee, 3)
        self.assertEqual(ligne_moins_urgente.quantite_accordee, 0)
        self.assertEqual(demande_urgente.statut, StatutDemande.EN_ATTENTE)
        self.assertEqual(demande_moins_urgente.statut, StatutDemande.EN_ATTENTE)

    def test_allocation_limits_restock_to_rotation_target(self):
        admin = User.objects.create_user(
            "admin-stock-rotation", password="test-pass-123", is_staff=True
        )
        client = client_connecte(admin)
        destination = Stock.objects.create(
            commerce=self.commerce,
            produit=self.produit,
            quantite=0,
            seuil_critique=0,
            capacite_max=20,
            duree_rotation_cible_jours=10,
        )
        MouvementStock.objects.create(
            stock=destination,
            commerce=self.commerce,
            produit=self.produit,
            type_mouvement="VENTE",
            quantite=3,
            stock_avant=3,
            stock_apres=0,
        )
        Stock.objects.create(
            commerce=self.autre_commerce,
            produit=self.produit,
            quantite=5,
            seuil_critique=1,
        )
        demande = DemandeAllocation.objects.create(
            commercant=self.marchand, commerce=self.commerce
        )
        LigneDemande.objects.create(
            demande=demande,
            produit=self.produit,
            quantite_demandee=5,
        )

        response = client.get("/api/stocks/affectations/apercu/")
        commerce_result = response.data["produits"][0]["commerces"][0]

        self.assertEqual(commerce_result["besoin"], 5)
        self.assertEqual(commerce_result["besoin_capacite"], 1)
        self.assertEqual(commerce_result["quantite_attribuee"], 1)

    def test_grossiste_can_read_stock_grid_and_prioritize_but_cannot_edit_stock(self):
        grossiste = User.objects.create_user("grossiste-stock", password="test-pass-123")
        grossiste.profil.role = Role.GROSSISTE
        grossiste.profil.save(update_fields=["role"])
        client = client_connecte(grossiste)
        stock = Stock.objects.create(
            commerce=self.commerce,
            produit=self.produit,
            quantite=8,
            seuil_critique=5,
        )

        stocks = client.get("/api/stocks/")
        self.assertEqual(stocks.status_code, 200)
        self.assertEqual([item["id"] for item in stocks.data], [stock.pk])
        self.assertEqual(
            client.get("/api/stocks/affectations/apercu/").status_code,
            200,
        )
        self.assertEqual(
            client.post("/api/stocks/", self.stock_data(), format="json").status_code,
            403,
        )
        self.assertEqual(
            client.patch(
                f"/api/stocks/{stock.pk}/",
                {"quantite": 2},
                format="json",
            ).status_code,
            403,
        )

    def test_admin_can_manage_catalogue_and_archive_product_without_losing_history(self):
        admin = User.objects.create_user(
            "admin-stock-catalogue", password="test-pass-123", is_staff=True
        )
        client = client_connecte(admin)
        payload = {
            "nom": "Semoule",
            "sku": "CAT-SEM-01",
            "categorie": "Épicerie",
            "description": "Semoule fine",
            "prix_unitaire_legal": "2.500",
            "plafond_ministere": "100",
        }

        self.assertEqual(
            self.client.post("/api/produits/", payload, format="json").status_code,
            403,
        )
        created = client.post("/api/produits/", payload, format="json")
        self.assertEqual(created.status_code, 201, created.content)
        produit_id = created.data["id"]
        self.assertEqual(created.data["sku"], "CAT-SEM-01")

        updated = client.patch(
            f"/api/produits/{produit_id}/",
            {"prix_unitaire_legal": "2.750"},
            format="json",
        )
        self.assertEqual(updated.status_code, 200, updated.content)
        self.assertEqual(updated.data["prix_unitaire_legal"], "2.750")

        stock = client.post(
            "/api/stocks/",
            self.stock_data(produit=produit_id, quantite=5),
            format="json",
        )
        self.assertEqual(stock.status_code, 201, stock.content)

        archived = client.delete(f"/api/produits/{produit_id}/")
        self.assertEqual(archived.status_code, 204)
        produit = Produit.objects.get(pk=produit_id)
        self.assertFalse(produit.actif)
        self.assertNotIn(
            produit_id,
            [item["id"] for item in client.get("/api/produits/").data],
        )
        self.assertIn(
            produit_id,
            [
                item["id"]
                for item in client.get(
                    "/api/produits/?inclure_inactifs=true"
                ).data
            ],
        )
        self.assertNotIn(
            produit_id,
            [item["produit"] for item in client.get("/api/stocks/").data],
        )
        self.assertEqual(
            client.get(f"/api/stocks/mouvements/?produit={produit_id}").status_code,
            200,
        )
        self.assertEqual(
            self.client.post(
                "/api/stocks/",
                self.stock_data(produit=produit_id),
                format="json",
            ).status_code,
            400,
        )
        restored = client.patch(
            f"/api/produits/{produit_id}/?inclure_inactifs=true",
            {"actif": True},
            format="json",
        )
        self.assertEqual(restored.status_code, 200, restored.content)
        self.assertTrue(restored.data["actif"])
        self.assertIn(
            produit_id,
            [item["produit"] for item in client.get("/api/stocks/").data],
        )

    def test_archived_product_cannot_be_added_to_a_new_demand(self):
        self.produit.actif = False
        self.produit.save(update_fields=["actif"])
        serializer = DemandeSerializer(data={
            "commerce": self.commerce.pk,
            "lignes": [{"produit": self.produit.pk, "quantite_demandee": "4"}],
        })

        self.assertFalse(serializer.is_valid())
        self.assertIn("archivé", str(serializer.errors))

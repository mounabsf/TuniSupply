from datetime import date
from datetime import timedelta
from decimal import Decimal

from django.contrib.auth import get_user_model
from rest_framework import status
from rest_framework.test import APITestCase

from comptes.models import Profil, Role
from ressources.models import CentreDistribution, RessourceSubventionnee

from .models import Fournisseur, Livraison

URL = "/api/fournisseurs/"


def creer_fournisseur(**kwargs):
    data = {"nom": "Grossiste Sfax", "zone_couverte": "Sfax", "capacite_livraison": "5000"}
    data.update(kwargs)
    return Fournisseur.objects.create(**data)


class FournisseurApiTestCase(APITestCase):
    def setUp(self):
        self.logistician = get_user_model().objects.create_user(
            username="supplier-logistician",
            password="test-pass",
        )
        Profil.objects.update_or_create(
            user=self.logistician,
            defaults={"role": Role.LOGISTICIEN},
        )
        self.logistician = get_user_model().objects.get(pk=self.logistician.pk)
        self.client.force_authenticate(self.logistician)


class EnregistrementTests(FournisseurApiTestCase):  # 7.1.4
    def test_creation_valide(self):
        r = self.client.post(URL, {"nom": "Centrale Sahel", "zone_couverte": "Sousse", "capacite_livraison": "3200"})
        self.assertEqual(r.status_code, status.HTTP_201_CREATED)
        self.assertEqual(r.data["statut"], "ACTIF")
        self.assertEqual(Fournisseur.objects.count(), 1)

    def test_champs_obligatoires(self):
        r = self.client.post(URL, {"nom": "", "zone_couverte": "", "capacite_livraison": "0"})
        self.assertEqual(r.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertEqual(set(r.data), {"nom", "zone_couverte", "capacite_livraison"})

    def test_statut_ignore_a_la_creation(self):
        r = self.client.post(URL, {"nom": "X", "zone_couverte": "Y", "capacite_livraison": "10", "statut": "SUSPENDU"})
        self.assertEqual(r.data["statut"], "ACTIF")


class HistoriqueTests(FournisseurApiTestCase):  # 7.2.3
    def test_historique_du_fournisseur_trie_par_date(self):
        f, autre = creer_fournisseur(), creer_fournisseur(nom="Autre")
        Livraison.objects.create(fournisseur=f, date_livraison=date(2026, 1, 5), quantite_livree=100)
        Livraison.objects.create(fournisseur=f, date_livraison=date(2026, 3, 5), quantite_livree=200, ponctuel=False)
        Livraison.objects.create(fournisseur=autre, date_livraison=date(2026, 2, 5), quantite_livree=999)
        r = self.client.get(f"{URL}{f.id}/livraisons/")
        self.assertEqual(r.status_code, 200)
        self.assertEqual([x["quantite_livree"] for x in r.data], ["200.00", "100.00"])

    def test_score_fiabilite(self):
        f = creer_fournisseur()
        Livraison.objects.create(fournisseur=f, date_livraison=date(2026, 1, 1), quantite_livree=1)
        Livraison.objects.create(fournisseur=f, date_livraison=date(2026, 1, 2), quantite_livree=1, conforme=False)
        self.assertEqual(self.client.get(f"{URL}{f.id}/").data["score_fiabilite"], 50)
        self.assertIsNone(self.client.get(f"{URL}{creer_fournisseur(nom='Vide').id}/").data["score_fiabilite"])


class StatutTests(FournisseurApiTestCase):  # 7.3.3
    def test_changement_de_statut(self):
        f = creer_fournisseur()
        for statut in ("SUSPENDU", "SOUS_SURVEILLANCE", "ACTIF"):
            r = self.client.put(f"{URL}{f.id}/statut/", {"statut": statut})
            self.assertEqual(r.status_code, 200)
            f.refresh_from_db()
            self.assertEqual(f.statut, statut)

    def test_statut_invalide(self):
        f = creer_fournisseur()
        self.assertEqual(self.client.put(f"{URL}{f.id}/statut/", {"statut": "INACTIF"}).status_code, 400)
        self.assertEqual(self.client.put(f"{URL}{f.id}/statut/", {"statut": "nimporte"}).status_code, 400)

    def test_statut_refuse_si_archive(self):
        f = creer_fournisseur(est_archive=True)
        self.assertEqual(self.client.put(f"{URL}{f.id}/statut/", {"statut": "ACTIF"}).status_code, 400)


class ArchivageTests(FournisseurApiTestCase):  # 7.4.3
    def test_archivage_conserve_l_historique(self):
        f = creer_fournisseur()
        Livraison.objects.create(fournisseur=f, date_livraison=date(2026, 1, 5), quantite_livree=100)
        r = self.client.post(f"{URL}{f.id}/archiver/")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(r.data["est_archive"])
        self.assertEqual(r.data["statut"], "INACTIF")
        self.assertEqual(Livraison.objects.filter(fournisseur=f).count(), 1)
        self.assertEqual(len(self.client.get(f"{URL}{f.id}/livraisons/").data), 1)

    def test_liste_exclut_les_archives_par_defaut(self):
        creer_fournisseur()
        creer_fournisseur(nom="Ancien", est_archive=True)
        self.assertEqual(len(self.client.get(URL).data), 1)
        self.assertEqual(len(self.client.get(URL + "?archives=true").data), 2)

    def test_double_archivage_refuse(self):
        f = creer_fournisseur()
        self.client.post(f"{URL}{f.id}/archiver/")
        self.assertEqual(self.client.post(f"{URL}{f.id}/archiver/").status_code, 400)

    def test_suppression_impossible(self):
        f = creer_fournisseur()
        self.assertEqual(self.client.delete(f"{URL}{f.id}/").status_code, 405)


class ReceptionSetup(FournisseurApiTestCase):
    def setUp(self):
        super().setUp()
        self.fournisseur = creer_fournisseur()
        self.centre = CentreDistribution.objects.create(
            nom="Centre de réception",
            adresse="Sfax",
            capacite_stockage="10000.00",
        )
        self.date_prevue = date.today() + timedelta(days=1)
        self.date_livraison = date.today()

    def payload(self, **overrides):
        data = {
            "centre": self.centre.pk,
            "id_lot": "FOUR-001",
            "type_ressource": "Farine",
            "quantite_livree": "125.50",
            "prix_achat_etat": "0.650",
            "date_peremption": (date.today() + timedelta(days=180)).isoformat(),
            "date_prevue": self.date_prevue.isoformat(),
            "date_livraison": self.date_livraison.isoformat(),
            "conforme": True,
        }
        data.update(overrides)
        return data

class ReceptionTests(ReceptionSetup):
    def test_receipt_creates_a_resource_lot_and_supplier_history(self):
        response = self.client.post(
            f"{URL}{self.fournisseur.pk}/livraisons/",
            self.payload(),
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        lot = RessourceSubventionnee.objects.get(id_lot="FOUR-001")
        livraison = Livraison.objects.get(fournisseur=self.fournisseur, ressource=lot)
        self.assertEqual(lot.centre, self.centre)
        self.assertEqual(lot.quantite_totale_lot, Decimal("125.50"))
        self.assertEqual(livraison.quantite_livree, Decimal("125.50"))
        self.assertTrue(livraison.ponctuel)
        self.assertEqual(response.data["id_lot"], "FOUR-001")
        self.assertEqual(
            self.client.get(f"{URL}{self.fournisseur.pk}/").data["score_fiabilite"],
            100,
        )
        lots = self.client.get("/api/ressources/lots/")
        self.assertEqual(lots.status_code, status.HTTP_200_OK)
        lot_details = next(item for item in lots.data if item["id"] == lot.pk)
        self.assertEqual(lot_details["fournisseur_nom"], self.fournisseur.nom)


class FournisseurPermissionTests(ReceptionSetup):
    def test_supplier_api_requires_logistician_or_admin(self):
        self.client.force_authenticate(user=None)
        self.assertEqual(self.client.get(URL).status_code, status.HTTP_401_UNAUTHORIZED)

        merchant = get_user_model().objects.create_user(username="supplier-merchant")
        Profil.objects.update_or_create(
            user=merchant,
            defaults={"role": Role.COMMERCANT},
        )
        self.client.force_authenticate(merchant)
        self.assertEqual(self.client.get(URL).status_code, status.HTTP_403_FORBIDDEN)

    def test_late_nonconforming_receipt_is_recorded_but_lot_is_not_usable(self):
        response = self.client.post(
            f"{URL}{self.fournisseur.pk}/livraisons/",
            self.payload(
                date_prevue=self.date_livraison.isoformat(),
                date_livraison=(self.date_livraison + timedelta(days=1)).isoformat(),
                conforme=False,
            ),
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        lot = RessourceSubventionnee.objects.get(id_lot="FOUR-001")
        livraison = Livraison.objects.get(ressource=lot)
        self.assertFalse(lot.conforme)
        self.assertFalse(livraison.conforme)
        self.assertFalse(livraison.ponctuel)
        self.assertEqual(lot.etat, "NON_CONFORME")

    def test_duplicate_lot_does_not_create_delivery(self):
        RessourceSubventionnee.objects.create(
            centre=self.centre,
            id_lot="FOUR-001",
            type_ressource="Farine",
            quantite_totale_lot="10.00",
            prix_achat_etat="0.650",
            date_peremption=date.today() + timedelta(days=180),
        )

        response = self.client.post(
            f"{URL}{self.fournisseur.pk}/livraisons/",
            self.payload(),
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(Livraison.objects.exists())

    def test_suspended_supplier_cannot_register_a_receipt(self):
        self.fournisseur.statut = Fournisseur.Statut.SUSPENDU
        self.fournisseur.save(update_fields=["statut"])

        response = self.client.post(
            f"{URL}{self.fournisseur.pk}/livraisons/",
            self.payload(),
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertFalse(Livraison.objects.exists())
        self.assertFalse(RessourceSubventionnee.objects.exists())

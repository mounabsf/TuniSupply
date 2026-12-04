from datetime import timedelta

from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from .models import CentreDistribution, RessourceSubventionnee, SeuilStock


class FonctionsAvanceesApiTests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.centre = CentreDistribution.objects.create(
            nom="Dépôt de Tunis", adresse="Zone industrielle", capacite_stockage=10000)
        self.aujourdhui = timezone.localdate()

    def creer_lot(self, id_lot, quantite, jours=100, type_ressource="Farine", conforme=True):
        return RessourceSubventionnee.objects.create(
            centre=self.centre, id_lot=id_lot, type_ressource=type_ressource,
            quantite_totale_lot=quantite, prix_achat_etat="0.500",
            date_peremption=self.aujourdhui + timedelta(days=jours), conforme=conforme)

    # ----- seuils (CRUD)
    def test_crud_des_seuils(self):
        rep = self.client.post("/api/ressources/seuils/",
                               {"type_ressource": "Farine", "seuil_critique": "1000"}, format="json")
        self.assertEqual(rep.status_code, 201)
        pk = rep.json()["id"]
        rep = self.client.put(f"/api/ressources/seuils/{pk}/",
                              {"type_ressource": "Farine", "seuil_critique": "1500"}, format="json")
        self.assertEqual(rep.status_code, 200)
        self.assertEqual(float(SeuilStock.objects.get(pk=pk).seuil_critique), 1500.0)
        self.assertEqual(self.client.delete(f"/api/ressources/seuils/{pk}/").status_code, 204)

    def test_seuil_unique_meme_avec_une_casse_differente(self):
        SeuilStock.objects.create(type_ressource="Farine", seuil_critique=1000)
        rep = self.client.post("/api/ressources/seuils/",
                               {"type_ressource": "  farine ", "seuil_critique": "500"}, format="json")
        self.assertEqual(rep.status_code, 400)
        self.assertEqual(rep.json()["type_ressource"], ["Un seuil existe déjà pour ce type de ressource."])

    def test_seuil_doit_etre_positif(self):
        rep = self.client.post("/api/ressources/seuils/",
                               {"type_ressource": "Farine", "seuil_critique": "0"}, format="json")
        self.assertEqual(rep.status_code, 400)
        self.assertIn("seuil_critique", rep.json())

    # ----- alertes de pénurie
    def test_alertes_de_penurie(self):
        SeuilStock.objects.create(type_ressource="Farine", seuil_critique=1000)
        SeuilStock.objects.create(type_ressource="Sucre", seuil_critique=1000)
        self.creer_lot("F-1", 400)                                   # Farine : 40 % du seuil
        self.creer_lot("L-1", 50, type_ressource="Lait")             # Lait : pas de seuil
        rep = self.client.get("/api/ressources/alertes/")
        self.assertEqual(rep.status_code, 200)
        donnees = rep.json()
        niveaux = {a["type_ressource"]: a["niveau"] for a in donnees["alertes"]}
        self.assertEqual(niveaux, {"Farine": "CRITIQUE", "Sucre": "CRITIQUE"})
        self.assertEqual(donnees["types_sans_seuil"], ["Lait"])
        self.assertEqual(donnees["resume"]["CRITIQUE"], 2)
        self.assertEqual(donnees["nb_seuils"], 2)

    def test_penurie_prevue(self):
        SeuilStock.objects.create(type_ressource="Farine", seuil_critique=1000)
        self.creer_lot("BIENTOT", 900, jours=10)
        self.creer_lot("LONG", 600, jours=200)
        alerte = self.client.get("/api/ressources/alertes/").json()["alertes"][0]
        self.assertEqual((alerte["nature"], alerte["niveau"]), ("PREVUE", "ELEVEE"))
        self.assertEqual(alerte["stock_projete"], 600.0)

    # ----- incohérences de volume
    def test_incoherences_de_volume(self):
        self.creer_lot("A", 7000)
        self.creer_lot("B", 6000, jours=-2, type_ressource="Lait")   # dépassement + volume périmé
        rep = self.client.get("/api/ressources/incoherences/")
        self.assertEqual(rep.status_code, 200)
        donnees = rep.json()
        codes = {i["code"] for i in donnees["incoherences"]}
        self.assertEqual(codes, {"DEPASSEMENT_CAPACITE", "VOLUME_NON_UTILISABLE"})
        self.assertEqual(donnees["nb_lots_analyses"], 2)
        self.assertEqual(len(donnees["regles"]), 4)

    def test_aucune_incoherence(self):
        self.creer_lot("A", 1000)
        donnees = self.client.get("/api/ressources/incoherences/").json()
        self.assertEqual(donnees["incoherences"], [])
        self.assertEqual(donnees["resume"]["total"], 0)
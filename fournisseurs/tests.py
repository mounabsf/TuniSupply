from datetime import date

from rest_framework import status
from rest_framework.test import APITestCase

from .models import Fournisseur, Livraison

URL = "/api/fournisseurs/"


def creer_fournisseur(**kwargs):
    data = {"nom": "Grossiste Sfax", "zone_couverte": "Sfax", "capacite_livraison": "5000"}
    data.update(kwargs)
    return Fournisseur.objects.create(**data)


class EnregistrementTests(APITestCase):  # 7.1.4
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


class HistoriqueTests(APITestCase):  # 7.2.3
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


class StatutTests(APITestCase):  # 7.3.3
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


class ArchivageTests(APITestCase):  # 7.4.3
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
        archive = creer_fournisseur(nom="Ancien", est_archive=True)
        self.assertEqual(len(self.client.get(URL).data), 1)
        archives = self.client.get(URL + "?archives=true")
        self.assertEqual([item["id"] for item in archives.data], [archive.id])

    def test_double_archivage_refuse(self):
        f = creer_fournisseur()
        self.client.post(f"{URL}{f.id}/archiver/")
        self.assertEqual(self.client.post(f"{URL}{f.id}/archiver/").status_code, 400)

    def test_suppression_impossible(self):
        f = creer_fournisseur()
        self.assertEqual(self.client.delete(f"{URL}{f.id}/").status_code, 405)


class FiltreStatutTests(APITestCase):
    def test_filtre_liste_par_statut(self):
        actif = creer_fournisseur(nom="Actif")
        suspendu = creer_fournisseur(nom="Suspendu", statut=Fournisseur.Statut.SUSPENDU)
        surveillance = creer_fournisseur(
            nom="Sous surveillance",
            statut=Fournisseur.Statut.SOUS_SURVEILLANCE,
        )
        archive = creer_fournisseur(
            nom="Archivé",
            statut=Fournisseur.Statut.INACTIF,
            est_archive=True,
        )

        for statut, attendu in (
            (Fournisseur.Statut.ACTIF, actif),
            (Fournisseur.Statut.SUSPENDU, suspendu),
            (Fournisseur.Statut.SOUS_SURVEILLANCE, surveillance),
        ):
            response = self.client.get(URL, {"statut": statut})
            self.assertEqual(response.status_code, status.HTTP_200_OK)
            self.assertEqual([item["id"] for item in response.data], [attendu.id])

        archives = self.client.get(URL, {"archives": "true", "statut": Fournisseur.Statut.INACTIF})
        self.assertEqual([item["id"] for item in archives.data], [archive.id])


class MatchingGrossisteTests(APITestCase):  # 7.5.2
    def test_capacity_thresholds_and_score_are_correct(self):
        creer_fournisseur(nom="Juste sous la demande", capacite_livraison="999.99")
        exact = creer_fournisseur(nom="Capacité exacte", capacite_livraison="1000")
        double = creer_fournisseur(nom="Capacité double", capacite_livraison="2000")
        surplus = creer_fournisseur(nom="Capacité supérieure", capacite_livraison="3000")

        response = self.client.get(URL + "recommandation/", {"zone": "Sfax", "quantite": "1000"})

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        recommendations = {item["nom"]: item for item in response.data["recommandations"]}
        excluded = {item["nom"]: item["raison"] for item in response.data["exclus"]}
        self.assertNotIn("Juste sous la demande", recommendations)
        self.assertIn("Capacité insuffisante", excluded["Juste sous la demande"])
        self.assertEqual(recommendations["Capacité exacte"]["criteres"]["capacite"], 50)
        self.assertEqual(recommendations["Capacité double"]["criteres"]["capacite"], 100)
        self.assertEqual(recommendations["Capacité supérieure"]["criteres"]["capacite"], 100)
        self.assertEqual(recommendations["Capacité double"]["id"], double.id)
        self.assertEqual(recommendations["Capacité exacte"]["id"], exact.id)
        self.assertEqual(recommendations["Capacité supérieure"]["id"], surplus.id)

    def test_recommandations_classent_et_expliquent_les_criteres(self):
        fiable = creer_fournisseur(nom="Fiable", capacite_livraison="2000")
        moins_fiable = creer_fournisseur(nom="Moins fiable", capacite_livraison="2000")
        for index in range(5):
            Livraison.objects.create(
                fournisseur=fiable,
                date_livraison=date(2026, 1, index + 1),
                quantite_livree=100,
                conforme=True,
                ponctuel=True,
            )
            Livraison.objects.create(
                fournisseur=moins_fiable,
                date_livraison=date(2026, 2, index + 1),
                quantite_livree=100,
                conforme=False,
                ponctuel=True,
            )

        response = self.client.get(URL + "recommandation/", {"zone": "Sfax", "quantite": "1000"})

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        recommendations = response.data["recommandations"]
        self.assertEqual(recommendations[0]["id"], fiable.id)
        self.assertEqual([item["rang"] for item in recommendations], [1, 2])
        self.assertEqual(recommendations[0]["distance_km"], 0)
        self.assertEqual(recommendations[0]["criteres"]["distance"], 100)
        self.assertEqual(recommendations[0]["criteres"]["capacite"], 100)
        self.assertEqual(recommendations[0]["criteres"]["fiabilite"], 75)
        self.assertEqual(recommendations[1]["criteres"]["fiabilite"], 25)

    def test_capacite_statut_et_archivage_sont_exclus_avec_une_raison(self):
        creer_fournisseur(nom="Capacité trop faible", capacite_livraison="999")
        creer_fournisseur(nom="Suspendu", statut=Fournisseur.Statut.SUSPENDU)
        creer_fournisseur(nom="Archivé", est_archive=True)

        response = self.client.get(URL + "recommandation/", {"zone": "Sfax", "quantite": "1000"})

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["recommandations"], [])
        exclus = {item["nom"]: item["raison"] for item in response.data["exclus"]}
        self.assertIn("Capacité insuffisante", exclus["Capacité trop faible"])
        self.assertIn("Suspendu", exclus["Suspendu"])
        self.assertEqual(exclus["Archivé"], "Fournisseur archivé")

    def test_parametres_invalides_sont_refuses(self):
        unknown_zone = self.client.get(URL + "recommandation/", {"zone": "Atlantide", "quantite": "100"})
        invalid_quantity = self.client.get(URL + "recommandation/", {"zone": "Sfax", "quantite": "0"})
        invalid_limit = self.client.get(URL + "recommandation/", {
            "zone": "Sfax", "quantite": "100", "limite": "21",
        })

        self.assertEqual(unknown_zone.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("zone", unknown_zone.data)
        self.assertEqual(invalid_quantity.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("quantite", invalid_quantity.data)
        self.assertEqual(invalid_limit.status_code, status.HTTP_400_BAD_REQUEST)
        self.assertIn("limite", invalid_limit.data)


class ModificationTests(APITestCase):
    def test_modification_des_informations_du_fournisseur(self):
        fournisseur = creer_fournisseur()

        response = self.client.patch(
            f"{URL}{fournisseur.id}/",
            {"nom": "Grossiste mis à jour", "zone_couverte": "Sfax, Sousse", "capacite_livraison": "6500"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_200_OK)
        fournisseur.refresh_from_db()
        self.assertEqual(fournisseur.nom, "Grossiste mis à jour")
        self.assertEqual(fournisseur.zone_couverte, "Sfax, Sousse")
        self.assertEqual(fournisseur.capacite_livraison, 6500)

    def test_fournisseur_archive_ne_peut_pas_etre_modifie(self):
        fournisseur = creer_fournisseur(est_archive=True)

        response = self.client.patch(
            f"{URL}{fournisseur.id}/",
            {"nom": "Modification refusée"},
            format="json",
        )

        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)
        fournisseur.refresh_from_db()
        self.assertEqual(fournisseur.nom, "Grossiste Sfax")

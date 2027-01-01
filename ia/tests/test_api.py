"""Endpoints HTTP : authentification, rôles, validation des paramètres, secrets, mode dégradé."""
import io
import os
from unittest import mock

from django.core.management import call_command
from django.core.management.base import CommandError
from django.test import SimpleTestCase, override_settings
from rest_framework.test import APIClient

from ia.models import AnalyseIA

from .base import CLE_FACTICE, BaseIATest, evaluation_ia, reponse_gemini


class ApiBase(BaseIATest):
    def setUp(self):
        super().setUp()
        self.demande_ = self.demande(self.commerce, [(self.sucre, 160)])
        self.lot_central("Sucre", 50)
        self.stock(self.commerce, self.sucre, 2, seuil=10)

    def client_de(self, user=None):
        client = APIClient()
        if user:
            client.force_login(user)
        return client

    def url_demande(self):
        return f"/api/ia/demandes/{self.demande_.pk}/analyse/"


class PermissionsTests(ApiBase):
    def test_matrice_des_roles_en_lecture(self):
        tous = {"admin": self.admin, "inspecteur": self.inspecteur, "grossiste": self.grossiste,
                "logisticien": self.logisticien, "commercant": self.commercant}
        matrice = {
            "/api/ia/statut/": {"admin"},
            self.url_demande(): {"admin", "inspecteur", "grossiste"},
            "/api/ia/comportements/": {"admin", "inspecteur"},
            "/api/ia/penurie/": {"admin", "inspecteur", "grossiste", "logisticien"},
            "/api/ia/synthese/": {"admin", "inspecteur", "grossiste"},
            "/api/ia/historique/": {"admin", "inspecteur", "grossiste"},
        }
        faux = self.gemini()
        for url, autorises in matrice.items():
            self.assertEqual(self.client_de().get(url).status_code, 401, f"{url} anonyme")
            for nom, user in tous.items():
                attendu = 200 if nom in autorises else 403
                self.assertEqual(self.client_de(user).get(url).status_code, attendu, f"{url} {nom}")
        faux.assert_not_called()      # aucune lecture ne consomme le quota Gemini

    def test_matrice_des_roles_en_ecriture(self):
        tous = {"inspecteur": self.inspecteur, "grossiste": self.grossiste,
                "logisticien": self.logisticien, "commercant": self.commercant}
        matrice = {
            self.url_demande(): {"inspecteur", "grossiste"},
            "/api/ia/comportements/analyser/": {"inspecteur"},
            "/api/ia/penurie/analyser/": {"inspecteur", "grossiste", "logisticien"},
        }
        for url, autorises in matrice.items():
            self.assertEqual(self.client_de().post(url, {}, format="json").status_code, 401)
            for nom, user in tous.items():
                faux = self.gemini({"analyses": [dict(evaluation_ia(), ref="D1"), dict(evaluation_ia(), ref="R1")],
                                    **evaluation_ia()})
                reponse = self.client_de(user).post(url, {}, format="json")
                self.assertEqual(reponse.status_code, 200 if nom in autorises else 403, f"{url} {nom}")
                if nom not in autorises:
                    faux.assert_not_called()

    def test_les_methodes_non_prevues_sont_refusees(self):
        client = self.client_de(self.admin)
        for url in ("/api/ia/comportements/", "/api/ia/synthese/", "/api/ia/historique/", "/api/ia/penurie/"):
            self.assertEqual(client.post(url, {}, format="json").status_code, 405)
            self.assertEqual(client.delete(url).status_code, 405)
        self.assertEqual(client.put(self.url_demande(), {}, format="json").status_code, 405)


class ValidationTests(ApiBase):
    def test_demande_inexistante(self):
        client = self.client_de(self.admin)
        self.assertEqual(client.get("/api/ia/demandes/999999/analyse/").status_code, 404)
        faux = self.gemini()
        self.assertEqual(client.post("/api/ia/demandes/999999/analyse/", {}, format="json").status_code, 404)
        faux.assert_not_called()

    def test_parametres_invalides(self):
        client = self.client_de(self.admin)
        for url in ("/api/ia/comportements/?produit=abc", "/api/ia/comportements/?niveau=XX",
                    "/api/ia/comportements/?statut=ZZ", "/api/ia/penurie/?produit=1.5",
                    "/api/ia/historique/?type=ZZ", "/api/ia/historique/?limite=x", "/api/ia/synthese/?produit=a"):
            self.assertEqual(client.get(url).status_code, 400, url)

    def test_corps_invalide(self):
        client = self.client_de(self.admin)
        for corps in ({"demande_ids": "abc"}, {"demande_ids": [1, "2"]}, {"demande_ids": [True]},
                      {"demande_ids": list(range(51))}, {"niveau": "ENORME"}, {"produit": "x"}):
            self.assertEqual(client.post("/api/ia/comportements/analyser/", corps, format="json").status_code,
                             400, corps)

    def test_valeurs_valides_acceptees(self):
        client = self.client_de(self.admin)
        reponse = client.get("/api/ia/comportements/?niveau=eleve&statut=TOUS&limite=5&gouvernorat=Tunis")
        self.assertEqual(reponse.status_code, 200)


class ContenuEtSecretsTests(ApiBase):
    def test_les_lectures_fonctionnent_sans_ia(self):
        with override_settings(GEMINI_API_KEY=""):
            client = self.client_de(self.admin)
            self.assertFalse(client.get("/api/ia/statut/").json()["ia"]["configuree"])
            comportements = client.get("/api/ia/comportements/").json()
            self.assertEqual(comportements["total"], 1)
            self.assertFalse(comportements["ia"]["configuree"])
            self.assertTrue(client.get("/api/ia/penurie/").json()["cellules"])
            self.assertEqual(client.get("/api/ia/synthese/").json()["demandes_en_attente"], 1)

    def test_la_cle_n_apparait_dans_aucune_reponse(self):
        client = self.client_de(self.admin)
        self.gemini(evaluation_ia(), {"analyses": [dict(evaluation_ia(), ref="D1")]},
                    {"analyses": [dict(evaluation_ia(), ref="R1")]}, (403, {}), (429, {}))
        reponses = [
            client.get("/api/ia/statut/"), client.get(self.url_demande()),
            client.post(self.url_demande(), {}, format="json"),
            client.post("/api/ia/comportements/analyser/", {}, format="json"),
            client.post("/api/ia/penurie/analyser/", {}, format="json"),
            client.post(self.url_demande(), {"forcer": True}, format="json"),           # clé refusée
            client.post("/api/ia/comportements/analyser/", {"forcer": True}, format="json"),  # quota
            client.get("/api/ia/historique/"), client.get("/api/ia/synthese/"),
            client.get("/api/ia/comportements/"), client.get("/api/ia/penurie/"),
        ]
        for reponse in reponses:
            self.assertEqual(reponse.status_code, 200)
            self.assertNotIn(CLE_FACTICE, reponse.content.decode())

    def test_identite_selon_les_permissions(self):
        admin = self.client_de(self.admin).get(self.url_demande()).json()
        inspecteur = self.client_de(self.inspecteur).get(self.url_demande()).json()
        self.assertEqual(admin["demande"]["commercant"], "Karim Ben Salah")
        self.assertIsNone(inspecteur["demande"]["commercant"])
        brut = self.client_de(self.inspecteur).get("/api/ia/comportements/").content.decode()
        for interdit in ("Karim", "Ben Salah", "commercant_t", "20 123 456", "12 rue du Secret"):
            self.assertNotIn(interdit, brut)

    def test_l_auteur_d_une_analyse_n_est_visible_que_de_l_administrateur(self):
        self.gemini(evaluation_ia())
        self.client_de(self.admin).post(self.url_demande(), {}, format="json")
        self.assertEqual(self.client_de(self.admin).get(self.url_demande()).json()["analyse"]["cree_par"], "admin_t")
        self.assertIsNone(self.client_de(self.inspecteur).get(self.url_demande()).json()["analyse"]["cree_par"])

    def test_gemini_en_panne_reste_une_reponse_200_avec_les_regles(self):
        self.gemini((429, {"error": {"status": "RESOURCE_EXHAUSTED"}}))
        reponse = self.client_de(self.admin).post(self.url_demande(), {}, format="json")
        corps = reponse.json()
        self.assertEqual(reponse.status_code, 200)
        self.assertFalse(corps["ia_disponible"])
        self.assertEqual(corps["erreur"]["code"], "QUOTA")
        self.assertEqual(corps["indicateurs"]["niveau_regles"], "MOYEN")
        self.assertEqual(AnalyseIA.objects.count(), 0)

    def test_parcours_complet_demande(self):
        self.gemini(evaluation_ia("MOYEN", 50, legitimacy="A_VERIFIER"))
        client = self.client_de(self.admin)
        avant = client.get(self.url_demande()).json()
        self.assertIsNone(avant["analyse"])
        apres = client.post(self.url_demande(), {}, format="json").json()
        self.assertEqual(apres["analyse"]["niveau"], "MOYEN")
        relu = client.get(self.url_demande()).json()
        self.assertEqual(relu["analyse"]["id"], apres["analyse"]["id"])
        self.assertTrue(relu["analyse"]["a_jour"])
        historique = client.get("/api/ia/historique/?type=DEMANDE").json()
        self.assertEqual(historique["total"], 1)
        self.assertEqual(historique["analyses"][0]["id"], apres["analyse"]["id"])

    def test_limitation_de_debit_des_analyses(self):
        from ia.api import ThrottleAnalyse
        with mock.patch.object(ThrottleAnalyse, "get_rate", return_value="2/hour"):
            self.gemini(evaluation_ia(), evaluation_ia(), evaluation_ia())
            client = self.client_de(self.admin)
            codes = [client.post(self.url_demande(), {"forcer": True}, format="json").status_code
                     for _ in range(3)]
        self.assertEqual(codes, [200, 200, 429])
        # la lecture n'est jamais limitée
        self.assertEqual(client.get(self.url_demande()).status_code, 200)


class CommandeIaCheckTests(BaseIATest):
    def lancer(self, *args):
        sortie = io.StringIO()
        call_command("ia_check", *args, stdout=sortie)
        return sortie.getvalue()

    @override_settings(GEMINI_API_KEY="")
    def test_cle_absente(self):
        with self.assertRaises(CommandError) as ctx:
            self.lancer()
        self.assertIn(".env", str(ctx.exception))

    def test_connexion_reussie_sans_afficher_la_cle(self):
        self.gemini({"statut": "ok"})
        sortie = self.lancer()
        self.assertIn("Connexion Gemini OK", sortie)
        self.assertIn("configurée", sortie)
        self.assertNotIn(CLE_FACTICE, sortie)

    def test_liste_des_modeles(self):
        self.gemini((200, {"models": [{"name": "models/m1", "supportedGenerationMethods": ["generateContent"]}]}),
                    {"statut": "ok"})
        self.assertIn("- m1", self.lancer("--modeles"))

    def test_echec_explicite(self):
        self.gemini((403, {}))
        with self.assertRaises(CommandError) as ctx:
            self.lancer()
        self.assertIn("CLE_INVALIDE", str(ctx.exception))
        self.assertNotIn(CLE_FACTICE, str(ctx.exception))


class ConfigurationTests(SimpleTestCase):
    def test_nombres_invalides_du_fichier_env_ont_une_valeur_par_defaut(self):
        from config.settings import _env_nombre
        with mock.patch.dict(os.environ, {"X_TEST": "abc", "Y_TEST": "12.5"}):
            self.assertEqual(_env_nombre("X_TEST", 30, float), 30.0)
            self.assertEqual(_env_nombre("Y_TEST", 30, float), 12.5)
            self.assertEqual(_env_nombre("ABSENT_TEST", 1, int), 1)
            self.assertEqual(_env_nombre("X_TEST", 1, int), 1)

    def test_la_cle_ne_figure_dans_aucun_fichier_source(self):
        """Garde-fou : aucune chaîne ressemblant à une clé Gemini dans le code de l'application ia."""
        import pathlib
        import re
        racine = pathlib.Path(__file__).resolve().parents[1]
        motif = re.compile(r"AIza[0-9A-Za-z_\-]{30,}|AQ\.[0-9A-Za-z_\-]{30,}")
        for chemin in racine.rglob("*.py"):
            self.assertIsNone(motif.search(chemin.read_text(encoding="utf-8")), chemin.name)

"""Tests du service Gemini centralisé : AUCUN appel réseau, aucune vraie clé."""
import io
import json
import socket
import urllib.error
from unittest import mock

from django.test import SimpleTestCase, override_settings

from ia import gemini_client
from ia.gemini_client import GeminiError

CLE_FACTICE = "CLE-DE-TEST-NE-DOIT-JAMAIS-APPARAITRE-123"
REGLAGES = dict(GEMINI_API_KEY=CLE_FACTICE, GEMINI_MODEL="modele-test",
                GEMINI_TIMEOUT_SECONDS=5, GEMINI_MAX_RETRIES=1)


def reponse_gemini(texte, fin="STOP"):
    return {"candidates": [{"finishReason": fin, "content": {"parts": [{"text": texte}]}}]}


def validateur_ok(data):
    if "x" not in data:
        raise ValueError("champ x manquant")
    return data


def appel(**kw):
    return gemini_client.generer_json(
        systeme="sys", utilisateur="usr", validateur=kw.pop("validateur", validateur_ok), **kw)


@override_settings(**REGLAGES)
class GenererJsonTests(SimpleTestCase):
    def setUp(self):
        patcher = mock.patch.object(gemini_client, "_pause")
        self.pause = patcher.start()
        self.addCleanup(patcher.stop)

    def faux_http(self, *sequence):
        """Remplace le transport : renvoie / lève successivement les éléments de `sequence`."""
        faux = mock.Mock(side_effect=list(sequence))
        patcher = mock.patch.object(gemini_client, "_requete_http", faux)
        patcher.start()
        self.addCleanup(patcher.stop)
        return faux

    # ---- succès ----
    def test_succes_et_secret_jamais_dans_l_url_ni_le_corps(self):
        faux = self.faux_http((200, reponse_gemini('{"x": 1}')))
        self.assertEqual(appel(), {"x": 1})
        methode, url, payload, cle, timeout = faux.call_args.args
        self.assertEqual((methode, cle, timeout), ("POST", CLE_FACTICE, 5.0))
        self.assertTrue(url.endswith("/models/modele-test:generateContent"))
        self.assertNotIn(CLE_FACTICE, url)
        self.assertNotIn(CLE_FACTICE, json.dumps(payload))
        self.assertEqual(payload["generationConfig"]["responseMimeType"], "application/json")

    def test_json_dans_une_cloture_markdown_est_accepte(self):
        self.faux_http((200, reponse_gemini('```json\n{"x": 2}\n```')))
        self.assertEqual(appel(), {"x": 2})

    def test_parties_de_reflexion_ignorees(self):
        corps = {"candidates": [{"finishReason": "STOP", "content": {"parts": [
            {"text": "je réfléchis", "thought": True}, {"text": '{"x": 3}'}]}}]}
        self.faux_http((200, corps))
        self.assertEqual(appel(), {"x": 3})

    # ---- configuration ----
    @override_settings(GEMINI_API_KEY="")
    def test_cle_absente_aucun_appel_reseau(self):
        faux = self.faux_http()
        with self.assertRaises(GeminiError) as ctx:
            appel()
        self.assertEqual(ctx.exception.code, "CLE_ABSENTE")
        self.assertIn(".env", ctx.exception.message_public)
        faux.assert_not_called()

    @override_settings(GEMINI_MODEL="../../etc/passwd")
    def test_nom_de_modele_dangereux_refuse_sans_appel(self):
        faux = self.faux_http()
        with self.assertRaises(GeminiError) as ctx:
            appel()
        self.assertEqual(ctx.exception.code, "MODELE")
        faux.assert_not_called()

    @override_settings(GEMINI_MODEL="models/gemini-test")
    def test_prefixe_models_retire(self):
        faux = self.faux_http((200, reponse_gemini('{"x": 1}')))
        appel()
        self.assertTrue(faux.call_args.args[1].endswith("/models/gemini-test:generateContent"))

    def test_configuration_publique_sans_la_cle(self):
        config = gemini_client.configuration_publique()
        self.assertTrue(config["configuree"])
        self.assertNotIn(CLE_FACTICE, json.dumps(config))

    # ---- erreurs HTTP ----
    def test_cle_refusee(self):
        for statut, corps in [(401, {}), (403, {"error": {"status": "PERMISSION_DENIED"}}),
                              (400, {"error": {"status": "INVALID_ARGUMENT",
                                               "message": "API key not valid. Please pass a valid API key."}})]:
            with self.subTest(statut=statut):
                self.faux_http((statut, corps))
                with self.assertRaises(GeminiError) as ctx:
                    appel()
                self.assertEqual(ctx.exception.code, "CLE_INVALIDE")

    def test_quota_non_reessaye(self):
        faux = self.faux_http((429, {"error": {"status": "RESOURCE_EXHAUSTED"}}))
        with self.assertRaises(GeminiError) as ctx:
            appel()
        self.assertEqual(ctx.exception.code, "QUOTA")
        self.assertEqual(faux.call_count, 1)
        self.pause.assert_not_called()

    def test_modele_introuvable_et_requete_refusee(self):
        self.faux_http((404, {}))
        with self.assertRaises(GeminiError) as ctx:
            appel()
        self.assertEqual(ctx.exception.code, "MODELE")
        self.faux_http((400, {"error": {"message": "mauvais champ"}}))
        with self.assertRaises(GeminiError) as ctx:
            appel()
        self.assertEqual(ctx.exception.code, "REQUETE")

    def test_erreur_serveur_reessayee_puis_echec(self):
        faux = self.faux_http((503, {}), (503, {}))
        with self.assertRaises(GeminiError) as ctx:
            appel()
        self.assertEqual(ctx.exception.code, "SERVICE")
        self.assertEqual(faux.call_count, 2)  # 1 essai + 1 nouvelle tentative
        self.pause.assert_called_once()

    def test_erreur_serveur_puis_succes(self):
        faux = self.faux_http((500, {}), (200, reponse_gemini('{"x": 1}')))
        self.assertEqual(appel(), {"x": 1})
        self.assertEqual(faux.call_count, 2)

    @override_settings(GEMINI_MAX_RETRIES=0)
    def test_sans_nouvelle_tentative(self):
        faux = self.faux_http((503, {}))
        with self.assertRaises(GeminiError):
            appel()
        self.assertEqual(faux.call_count, 1)

    # ---- réseau ----
    def test_delai_depasse(self):
        for exc in (TimeoutError(), urllib.error.URLError(socket.timeout())):
            with self.subTest(exc=type(exc).__name__):
                self.faux_http(exc, exc)
                with self.assertRaises(GeminiError) as ctx:
                    appel()
                self.assertEqual(ctx.exception.code, "TIMEOUT")

    def test_reseau_indisponible(self):
        self.faux_http(urllib.error.URLError("dns"), urllib.error.URLError("dns"))
        with self.assertRaises(GeminiError) as ctx:
            appel()
        self.assertEqual(ctx.exception.code, "RESEAU")

    # ---- contenu de la réponse ----
    def test_reponses_inutilisables(self):
        cas = {
            "REPONSE_INVALIDE": reponse_gemini("ceci n'est pas du JSON"),
            "REPONSE_VIDE": {"candidates": []},
            "REPONSE_TRONQUEE": reponse_gemini('{"x": ', fin="MAX_TOKENS"),
            "REPONSE_BLOQUEE": reponse_gemini("", fin="SAFETY"),
        }
        for code, corps in cas.items():
            with self.subTest(code=code):
                self.faux_http((200, corps))
                with self.assertRaises(GeminiError) as ctx:
                    appel()
                self.assertEqual(ctx.exception.code, code)

    def test_prompt_bloque(self):
        self.faux_http((200, {"promptFeedback": {"blockReason": "SAFETY"}}))
        with self.assertRaises(GeminiError) as ctx:
            appel()
        self.assertEqual(ctx.exception.code, "REPONSE_BLOQUEE")

    def test_validateur_qui_refuse(self):
        self.faux_http((200, reponse_gemini('{"y": 1}')))
        with self.assertRaises(GeminiError) as ctx:
            appel()
        self.assertEqual(ctx.exception.code, "REPONSE_INVALIDE")

    # ---- confidentialité ----
    def test_la_cle_n_apparait_dans_aucune_erreur_ni_journal(self):
        sequences = [(401, {"error": {"message": f"clé {CLE_FACTICE} refusée"}}),
                     (503, {}), urllib.error.URLError(CLE_FACTICE)]
        for element in sequences:
            self.faux_http(element, element)
            with self.assertLogs("ia.gemini", level="WARNING") as journaux:
                with self.assertRaises(GeminiError) as ctx:
                    appel()
            texte = " ".join([str(ctx.exception), ctx.exception.message_public,
                              ctx.exception.detail, *journaux.output])
            self.assertNotIn(CLE_FACTICE, texte)

    # ---- utilitaires ----
    def test_tester_connexion(self):
        self.faux_http((200, reponse_gemini('{"statut": "ok"}')))
        resultat = gemini_client.tester_connexion()
        self.assertTrue(resultat["ok"])
        self.assertEqual(resultat["modele"], "modele-test")

    def test_tester_connexion_reponse_inattendue(self):
        self.faux_http((200, reponse_gemini('{"statut": "ko"}')))
        with self.assertRaises(GeminiError) as ctx:
            gemini_client.tester_connexion()
        self.assertEqual(ctx.exception.code, "REPONSE_INVALIDE")

    def test_lister_modeles_garde_ceux_qui_generent_du_texte(self):
        self.faux_http((200, {"models": [
            {"name": "models/a-flash", "supportedGenerationMethods": ["generateContent"]},
            {"name": "models/embed", "supportedGenerationMethods": ["embedContent"]},
        ]}))
        self.assertEqual(gemini_client.lister_modeles(), ["a-flash"])


@override_settings(**REGLAGES)
class TransportTests(SimpleTestCase):
    """Le vrai `_requete_http`, avec urllib simulé : en-tête de clé et lecture des erreurs."""

    def test_la_cle_est_envoyee_dans_l_en_tete_pas_dans_l_url(self):
        faux_reponse = mock.MagicMock()
        faux_reponse.__enter__.return_value.status = 200
        faux_reponse.__enter__.return_value.read.return_value = b'{"ok": true}'
        with mock.patch("urllib.request.urlopen", return_value=faux_reponse) as urlopen:
            statut, corps = gemini_client._requete_http("POST", "https://x/y", {"a": 1}, CLE_FACTICE, 3)
        requete = urlopen.call_args.args[0]
        self.assertEqual((statut, corps), (200, {"ok": True}))
        self.assertEqual(requete.get_header("X-goog-api-key"), CLE_FACTICE)
        self.assertNotIn(CLE_FACTICE, requete.full_url)
        self.assertEqual(urlopen.call_args.kwargs["timeout"], 3)

    def test_erreur_http_lue_sans_lever(self):
        erreur = urllib.error.HTTPError("https://x", 429, "Too Many", {},
                                        io.BytesIO(b'{"error": {"status": "RESOURCE_EXHAUSTED"}}'))
        with mock.patch("urllib.request.urlopen", side_effect=erreur):
            statut, corps = gemini_client._requete_http("GET", "https://x", None, CLE_FACTICE, 3)
        self.assertEqual(statut, 429)
        self.assertEqual(corps["error"]["status"], "RESOURCE_EXHAUSTED")

    def test_corps_non_json_donne_un_dict_vide(self):
        self.assertEqual(gemini_client._decoder(b"<html>"), {})
        self.assertEqual(gemini_client._decoder(b"[1, 2]"), {})

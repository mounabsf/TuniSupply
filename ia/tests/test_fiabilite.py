"""Fiabilité de l'intégration Gemini : erreurs HTTP, nouvelles tentatives, cache, origine des résultats."""
import logging
from unittest import mock

from django.test import override_settings

from comptes.models import Role
from ia import gemini_client, services
from ia.models import AnalyseIA

from .base import CLE_FACTICE, BaseIATest, evaluation_ia


def lot(*refs, synthese="Synthèse de test.", reco=("Contrôler les stocks",)):
    corps = {"analyses": [dict(evaluation_ia("MOYEN", 50), ref=r) for r in refs]}
    if synthese is not None:
        corps["synthese"] = synthese
        corps["recommandations_globales"] = list(reco)
    return corps


class ErreursHttpTests(BaseIATest):
    """404 / 503 / clé / JSON invalide, au niveau du client puis du service."""

    def setUp(self):
        super().setUp()
        patcher = mock.patch.object(gemini_client, "_pause")
        self.pause = patcher.start()
        self.addCleanup(patcher.stop)
        self.suspects = []
        for i in range(2):
            commerce = self.nouveau_commerce(f"S{i}", self.tunis, f"adr {i}", 36.7 + i / 100, 10.3)
            self.suspects.append(self.demande(commerce, [(self.sucre, 250)]))

    def analyser(self, **kw):
        return services.analyser_comportements(self.admin, Role.ADMIN, **kw)

    @override_settings(GEMINI_MAX_RETRIES=2)
    def test_404_modele_introuvable_n_est_pas_reessaye(self):
        faux = self.gemini((404, {"error": {"status": "NOT_FOUND", "message": "models/x is not found"}}))
        res = self.analyser()
        self.assertEqual(faux.call_count, 1)
        self.pause.assert_not_called()
        self.assertFalse(res["ia_disponible"])
        self.assertEqual(res["erreur"]["code"], "MODELE")
        self.assertEqual(AnalyseIA.objects.count(), 0)
        # les résultats de secours sont signalés comme venant des règles, jamais de Gemini
        self.assertEqual({l["origine"] for l in res["lignes"]}, {"REGLES"})
        self.assertEqual(res["nb_analysees"], 0)

    @override_settings(GEMINI_MAX_RETRIES=2)
    def test_400_requete_invalide_n_est_pas_reessayee(self):
        faux = self.gemini((400, {"error": {"status": "INVALID_ARGUMENT", "message": "bad"}}))
        self.assertEqual(self.analyser()["erreur"]["code"], "REQUETE")
        self.assertEqual(faux.call_count, 1)

    @override_settings(GEMINI_MAX_RETRIES=2)
    def test_503_puis_succes_apres_nouvelles_tentatives(self):
        faux = self.gemini((503, {}), (503, {}), lot("D1", "D2"))
        with self.assertLogs("ia.gemini", level=logging.WARNING) as journal:
            res = self.analyser()
        self.assertEqual(faux.call_count, 3)
        self.assertEqual([c.args[0] for c in self.pause.call_args_list], [1.0, 2.0])  # délai progressif
        self.assertTrue(res["ia_disponible"])
        self.assertEqual((res["nb_analysees"], res["nb_nouvelles"]), (2, 2))
        self.assertEqual({l["origine"] for l in res["lignes"]}, {"GEMINI"})
        self.assertTrue(any("SERVICE" in ligne and "http=503" in ligne for ligne in journal.output))

    @override_settings(GEMINI_MAX_RETRIES=2)
    def test_503_persistant_s_arrete_apres_deux_nouvelles_tentatives(self):
        faux = self.gemini((503, {}), (503, {}), (503, {}), (503, {}))
        res = self.analyser()
        self.assertEqual(faux.call_count, 3)                      # 1 appel + 2 nouvelles tentatives
        self.assertFalse(res["ia_disponible"])
        self.assertEqual(res["erreur"]["code"], "SERVICE")
        self.assertEqual({l["origine"] for l in res["lignes"]}, {"REGLES"})

    @override_settings(GEMINI_MAX_RETRIES=10)
    def test_jamais_plus_de_deux_nouvelles_tentatives(self):
        faux = self.gemini(*[(503, {})] * 12)
        self.analyser()
        self.assertEqual(faux.call_count, 3)

    @override_settings(GEMINI_MAX_RETRIES=2)
    def test_quota_429_n_est_pas_reessaye(self):
        faux = self.gemini((429, {"error": {"status": "RESOURCE_EXHAUSTED", "message": "quota"}}))
        self.assertEqual(self.analyser()["erreur"]["code"], "QUOTA")
        self.assertEqual(faux.call_count, 1)

    def test_erreur_de_cle_api(self):
        for code in (401, 403):
            self.gemini((code, {"error": {"status": "PERMISSION_DENIED", "message": "API key not valid"}}))
            res = self.analyser()
            self.assertEqual(res["erreur"]["code"], "CLE_INVALIDE")
            self.assertNotIn(CLE_FACTICE, str(res))

    @override_settings(GEMINI_API_KEY="")
    def test_cle_absente_aucun_appel(self):
        faux = self.gemini()
        res = self.analyser()
        self.assertEqual(res["erreur"]["code"], "CLE_ABSENTE")
        faux.assert_not_called()

    def test_json_invalide(self):
        faux = self.gemini((200, {"candidates": [{"finishReason": "STOP",
                                                  "content": {"parts": [{"text": "ceci n'est pas du JSON {"}]}}]}))
        res = self.analyser()
        self.assertEqual(res["erreur"]["code"], "REPONSE_INVALIDE")
        self.assertEqual(faux.call_count, 1)
        self.assertEqual(AnalyseIA.objects.count(), 0)

    def test_message_technique_garde_dans_les_logs_sans_cle(self):
        self.gemini((404, {"error": {"status": "NOT_FOUND",
                                     "message": "models/x not found. key=AIza" + "a" * 35}}))
        with self.assertLogs("ia.gemini", level=logging.WARNING) as journal:
            self.analyser()
        texte = " ".join(journal.output)
        self.assertIn("NOT_FOUND", texte)
        self.assertIn("not found", texte)
        self.assertNotIn("AIza" + "a" * 35, texte)
        self.assertNotIn(CLE_FACTICE, texte)

    def test_url_sans_doublon_models_et_cle_en_en_tete(self):
        for modele in ("modele-test", "models/modele-test"):
            with override_settings(GEMINI_MODEL=modele):
                faux = self.gemini(lot("D1", "D2"))
                self.analyser(forcer=True)
                _, url, _, cle, _ = faux.call_args.args
                self.assertTrue(url.endswith("/v1beta/models/modele-test:generateContent"), url)
                self.assertEqual(url.count("models/"), 1)
                self.assertNotIn(CLE_FACTICE, url)
                self.assertEqual(cle, CLE_FACTICE)


class CacheEtOrigineTests(BaseIATest):
    def setUp(self):
        super().setUp()
        for i in range(3):
            commerce = self.nouveau_commerce(f"S{i}", self.tunis, f"adr {i}", 36.7 + i / 100, 10.3)
            self.demande(commerce, [(self.sucre, 250)])

    def analyser(self, **kw):
        return services.analyser_comportements(self.admin, Role.ADMIN, **kw)

    def test_premiere_analyse_appelle_gemini(self):
        faux = self.gemini(lot("D1", "D2", "D3"))
        res = self.analyser()
        self.assertEqual(faux.call_count, 1)
        self.assertTrue(res["appel_gemini"])
        self.assertEqual((res["nb_depuis_cache"], res["nb_nouvelles"], res["nb_analysees"]), (0, 3, 3))
        self.assertEqual({l["origine"] for l in res["lignes"]}, {"GEMINI"})
        self.assertTrue(res["synthese_fournie"])

    def test_analyse_normale_utilise_le_cache(self):
        faux = self.gemini(lot("D1", "D2", "D3"))
        self.analyser()
        res = self.analyser()
        self.assertEqual(faux.call_count, 1)                      # aucun nouvel appel
        self.assertFalse(res["appel_gemini"])
        self.assertEqual((res["nb_depuis_cache"], res["nb_nouvelles"], res["nb_analysees"]), (3, 0, 3))
        self.assertEqual({l["origine"] for l in res["lignes"]}, {"CACHE"})
        self.assertEqual(AnalyseIA.objects.count(), 3)

    def test_sans_memoire_contourne_le_cache(self):
        faux = self.gemini(lot("D1", "D2", "D3"), lot("D1", "D2", "D3", synthese="Nouvelle synthèse."))
        self.analyser()
        res = self.analyser(forcer=True)
        self.assertEqual(faux.call_count, 2)                      # un vrai second appel
        self.assertEqual((res["nb_depuis_cache"], res["nb_nouvelles"]), (0, 3))
        self.assertEqual({l["origine"] for l in res["lignes"]}, {"GEMINI"})
        self.assertEqual(res["synthese"], "Nouvelle synthèse.")
        self.assertEqual(AnalyseIA.objects.count(), 6)            # l'historique est conservé

    def test_cache_partiel_reanalyse_tout_le_lot(self):
        self.gemini(lot("D1"))
        self.analyser(ids=[services._candidats("EN_ATTENTE", None, None, None)[0][0].pk])
        faux = self.gemini(lot("D1", "D2", "D3"))
        res = self.analyser()
        # l'analyse isolée ne couvre pas le lot affiché : tout est renvoyé pour une synthèse cohérente
        self.assertEqual((res["nb_depuis_cache"], res["nb_nouvelles"], res["nb_analysees"]), (0, 3, 3))
        self.assertEqual([l["origine"] for l in res["lignes"]], ["GEMINI"] * 3)
        self.assertEqual(faux.call_count, 1)

    def test_synthese_jamais_fabriquee(self):
        self.gemini(lot("D1", "D2", "D3", synthese=None))
        res = self.analyser()
        self.assertEqual(res["synthese"], "")
        self.assertEqual(res["recommandations_globales"], [])
        self.assertFalse(res["synthese_fournie"])

    def test_lot_partiel_signale(self):
        self.gemini(lot("D1", "D2"))                              # D3 absent de la réponse
        res = self.analyser()
        self.assertTrue(res["ia_disponible"])
        self.assertTrue(res["partiel"])
        self.assertEqual(sorted(l["origine"] for l in res["lignes"]), ["GEMINI", "GEMINI", "REGLES"])

    def test_resultats_complets_contiennent_score_motifs_et_recommandations(self):
        self.gemini(lot("D1", "D2", "D3"))
        for ligne in self.analyser()["lignes"]:
            a = ligne["analyse"]
            self.assertIn(a["niveau"], ("FAIBLE", "MOYEN", "ELEVE"))
            self.assertTrue(0 <= a["score"] <= 100)
            self.assertTrue(a["resume"] and a["motifs"] and a["recommandations"])

    def test_pas_de_repetition_de_texte_apres_traduction_des_references(self):
        corps = lot("D1", "D2", "D3", synthese="Voir C1 et la demande D1.")
        corps["analyses"][0].update(summary="Le commerce C1 est suspect.", reasons=["Antécédents du commerce C1"],
                                    recommendations=["Vérifier le commerce C1", "Contrôler du commerce C1"])
        self.gemini(corps)
        res = self.analyser()
        textes = " ".join([res["synthese"]] + [t for l in res["lignes"] for t in
                                              [l["analyse"]["resume"], *l["analyse"]["motifs"],
                                               *l["analyse"]["recommandations"]]])
        self.assertNotIn("le commerce le commerce", textes.lower())
        self.assertNotIn("commerce le commerce", textes.lower())
        self.assertNotIn("la demande la demande", textes.lower())
        self.assertIn("commerce de la demande n°", textes)

    def test_pluriel_des_commerces_lisible(self):
        corps = lot("D1", "D2", "D3", synthese="Surveiller les commerces C1, C2 et C3 ainsi que le commerce C1.")
        self.gemini(corps)
        synthese = self.analyser()["synthese"]
        self.assertRegex(synthese, r"commerces des demandes n°\d+, n°\d+ et n°\d+")
        self.assertNotIn("commerces le commerce", synthese)
        self.assertNotRegex(synthese, r"demande n°\d+ et le commerce")

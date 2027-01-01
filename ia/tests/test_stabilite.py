"""Stabilité : double comptage, niveau CRITIQUE, invalidation du cache, synthèse restituée, Gemini en erreur."""
from anomalies.models import TypeAnomalie
from comptes.models import Role
from demandes.models import LigneDemande
from ia import indicateurs, schemas, services
from ia.models import AnalyseIA

from .base import BaseIATest, evaluation_ia


def lot(*refs, synthese="Synthèse.", reco=("Vérifier.",)):
    return {"analyses": [dict(evaluation_ia("MOYEN", 50), ref=r) for r in refs],
            "synthese": synthese, "recommandations_globales": list(reco)}


class DoubleComptageTests(BaseIATest):
    def ev(self, demande):
        return indicateurs.evaluer_demandes([demande])[demande.pk]

    def neuf(self, nom="Neuf"):
        return self.nouveau_commerce(nom, self.tunis, "adresse", 36.9, 10.1)

    def test_depassement_et_cumul_ne_penalisent_pas_deux_fois_la_meme_quantite(self):
        commerce = self.neuf()
        self.demande(commerce, [(self.sucre, 120)], jours=20)
        ev = self.ev(self.demande(commerce, [(self.sucre, 250)]))
        par_code = {s["code"]: s for s in ev["signaux"]}
        # dépassement 2,5x = 50 pts ; cumul (370/100 = 3,7x) = 25 pts : seul le plus sévère compte
        self.assertEqual(ev["score_regles"], 50)
        self.assertEqual(par_code["DEPASSEMENT_PLAFOND"]["points"], 50)
        self.assertEqual(par_code["CUMUL_30J"]["points"], 0)
        self.assertEqual(par_code["CUMUL_30J"]["donnees"]["compte_dans"], "DEPASSEMENT_PLAFOND")
        self.assertEqual(par_code["CUMUL_30J"]["donnees"]["points_non_comptes"], 25)
        self.assertEqual(sum(s["points"] for s in ev["signaux"]), ev["score_regles"])

    def test_cumul_seul_est_compte_quand_la_demande_est_sous_le_plafond(self):
        commerce = self.neuf()
        self.demande(commerce, [(self.sucre, 150)], jours=20)
        self.demande(commerce, [(self.sucre, 150)], jours=25)
        ev = self.ev(self.demande(commerce, [(self.sucre, 40)]))
        self.assertEqual(ev["score_regles"], 25)
        self.assertNotIn("DEPASSEMENT_PLAFOND", [s["code"] for s in ev["signaux"]])

    def test_cumul_plus_severe_remplace_le_depassement(self):
        commerce = self.neuf()
        for jours in (28, 26, 24):
            self.demande(commerce, [(self.sucre, 100)], jours=jours)
        ev = self.ev(self.demande(commerce, [(self.sucre, 120)]))     # dépassement 1,2x = 20 ; cumul 4,2x = 25
        par_code = {s["code"]: s for s in ev["signaux"]}
        self.assertEqual((par_code["CUMUL_30J"]["points"], par_code["DEPASSEMENT_PLAFOND"]["points"]), (25, 0))
        self.assertEqual(ev["score_regles"], 25)

    def test_la_repetition_des_demandes_reste_un_signal_distinct(self):
        commerce = self.neuf()
        for jours in (8, 6, 4):
            self.demande(commerce, [(self.sucre, 150)], jours=jours)
        ev = self.ev(self.demande(commerce, [(self.sucre, 250)]))
        par_code = {s["code"]: s for s in ev["signaux"]}
        self.assertEqual(par_code["FREQUENCE_ELEVEE"]["points"], 15)     # 4 demandes en 14 jours
        self.assertEqual(ev["score_regles"], 65)                          # 50 (volume, une fois) + 15
        self.assertEqual(sum(s["points"] for s in ev["signaux"]), 65)

    def test_signalements_decrits_comme_non_verifies(self):
        commerce = self.neuf()
        self.signalement(commerce)
        ev = self.ev(self.demande(commerce, [(self.sucre, 40)]))
        detail = next(s for s in ev["signaux"] if s["code"] == "ANOMALIES_LIEES")["detail"]
        self.assertIn("pas tous vérifiés", detail)


class NiveauCritiqueTests(BaseIATest):
    def test_seuils_identiques_partout(self):
        self.assertEqual(schemas.BORNES_SCORE,
                         {"FAIBLE": (0, 29), "MOYEN": (30, 59), "ELEVE": (60, 84), "CRITIQUE": (85, 100)})
        for score in range(0, 101):
            niveau = schemas.niveau_pour_score(score)
            bas, haut = schemas.BORNES_SCORE[niveau]
            self.assertTrue(bas <= score <= haut)
        self.assertEqual(set(services.ORDRE), set(schemas.NIVEAUX))

    def test_gemini_peut_repondre_critique_et_le_score_est_aligne(self):
        res = schemas.valider_evaluation(evaluation_ia("CRITIQUE", 70))
        self.assertEqual(res["risk_level"], "CRITIQUE")
        self.assertEqual(services.fusionner("MOYEN", 40, res)[:2], ("CRITIQUE", 85))

    def test_les_regles_relevent_jusqu_a_critique_jamais_l_inverse(self):
        self.assertEqual(services.fusionner("CRITIQUE", 95, evaluation_ia("ELEVE", 70))[:2], ("CRITIQUE", 95))

    def test_anciennes_analyses_eleve_restent_lisibles(self):
        demande = self.demande(self.commerce, [(self.sucre, 160)])
        ancienne = AnalyseIA.objects.create(type_analyse="COMPORTEMENT", demande=demande, niveau_regles="ELEVE",
                                            score_regles=90, niveau="ELEVE", score=90, empreinte="x" * 64,
                                            resultat={"summary": "ancienne"})
        vue = services.serialiser(ancienne, a_jour=False)
        self.assertEqual((vue["niveau"], vue["score"]), ("ELEVE", 90))

    def test_statistiques_incluent_critique(self):
        res = services.synthese(Role.ADMIN)
        self.assertIn("CRITIQUE", res["repartition_regles"])
        self.assertIn("CRITIQUE", res["repartition_analyses_ia"])


class InvalidationCacheTests(BaseIATest):
    """Toute donnée qui entre dans le score invalide l'analyse enregistrée."""

    def setUp(self):
        super().setUp()
        self.commerce_x = self.nouveau_commerce("Cible", self.tunis, "adresse", 36.9, 10.1)

    def preparer(self):
        self.cible = self.demande(self.commerce_x, [(self.sucre, 250)])
        self.faux = self.gemini(lot("D1"), lot("D1"))
        services.analyser_comportements(self.admin, Role.ADMIN)
        ligne = services.lister_comportements(Role.ADMIN)["lignes"][0]
        self.assertTrue(ligne["analyse"]["a_jour"])
        self.assertEqual(ligne["origine"], "CACHE")

    def verifier_perimee(self):
        ligne = services.lister_comportements(Role.ADMIN)["lignes"][0]
        self.assertFalse(ligne["analyse"]["a_jour"])
        self.assertEqual(ligne["origine"], "PERIMEE")      # jamais présentée comme une analyse actuelle
        res = services.analyser_comportements(self.admin, Role.ADMIN)   # SANS forcer : doit rappeler Gemini
        self.assertEqual(self.faux.call_count, 2)
        self.assertEqual((res["nb_depuis_cache"], res["nb_nouvelles"]), (0, 1))
        self.assertEqual(res["lignes"][0]["origine"], "GEMINI")

    def test_modification_de_la_quantite(self):
        self.preparer()
        LigneDemande.objects.filter(demande=self.cible).update(quantite_demandee=300)
        self.verifier_perimee()

    def test_modification_du_stock(self):
        self.preparer()
        self.stock(self.commerce_x, self.sucre, 10)
        self.verifier_perimee()

    def test_modification_du_stock_existant(self):
        stock = self.stock(self.commerce_x, self.sucre, 10)
        self.preparer()
        stock.quantite = 20
        stock.save()
        self.verifier_perimee()

    def test_modification_du_plafond(self):
        self.preparer()
        self.sucre.plafond_ministere = 120
        self.sucre.save()
        self.verifier_perimee()

    def test_nouveau_signalement(self):
        self.preparer()
        self.signalement(self.commerce_x, TypeAnomalie.AUTRE)
        self.verifier_perimee()

    def test_rien_ne_change_rien_ne_perime(self):
        self.preparer()
        res = services.analyser_comportements(self.admin, Role.ADMIN)
        self.assertEqual((self.faux.call_count, res["nb_depuis_cache"]), (1, 1))


class SyntheseEnCacheTests(BaseIATest):
    def setUp(self):
        super().setUp()
        for i in range(2):
            self.demande(self.nouveau_commerce(f"S{i}", self.tunis, f"a{i}", 36.7 + i / 100, 10.3),
                         [(self.sucre, 250)])

    def test_comportements_synthese_et_recommandations_restituees(self):
        faux = self.gemini(lot("D1", "D2", synthese="Deux demandes à vérifier.", reco=("Contrôler.", "Comparer.")))
        premiere = services.analyser_comportements(self.admin, Role.ADMIN)
        seconde = services.analyser_comportements(self.admin, Role.ADMIN)
        self.assertEqual(faux.call_count, 1)
        self.assertFalse(seconde["appel_gemini"])
        self.assertEqual(seconde["nb_depuis_cache"], 2)
        for cle in ("synthese", "recommandations_globales"):
            self.assertEqual(seconde[cle], premiere[cle])
        self.assertEqual(seconde["synthese"], "Deux demandes à vérifier.")
        self.assertTrue(seconde["synthese_fournie"])

    def test_sans_memoire_regenere_et_met_le_cache_a_jour(self):
        faux = self.gemini(lot("D1", "D2", synthese="Ancienne."), lot("D1", "D2", synthese="Nouvelle."))
        services.analyser_comportements(self.admin, Role.ADMIN)
        res = services.analyser_comportements(self.admin, Role.ADMIN, forcer=True)
        self.assertEqual((faux.call_count, res["synthese"]), (2, "Nouvelle."))
        # la mémoire contient maintenant la nouvelle synthèse
        self.assertEqual(services.analyser_comportements(self.admin, Role.ADMIN)["synthese"], "Nouvelle.")
        self.assertEqual(faux.call_count, 2)

    def test_synthese_absente_reste_absente(self):
        self.gemini({"analyses": [dict(evaluation_ia(), ref="D1"), dict(evaluation_ia(), ref="D2")]})
        services.analyser_comportements(self.admin, Role.ADMIN)
        res = services.analyser_comportements(self.admin, Role.ADMIN)
        self.assertEqual((res["synthese"], res["recommandations_globales"], res["synthese_fournie"]),
                         ("", [], False))

    def test_penurie_synthese_restituee(self):
        self.lot_central("Sucre", 100)
        self.stock(self.commerce, self.sucre, 5, seuil=10)
        faux = self.gemini({"analyses": [dict(evaluation_ia("ELEVE", 80), ref="R1")],
                            "synthese": "Tunis sous tension.", "recommandations_globales": ["Anticiper."]})
        services.analyser_penurie(self.admin, Role.ADMIN)
        res = services.analyser_penurie(self.admin, Role.ADMIN)
        self.assertEqual(faux.call_count, 1)
        self.assertEqual((res["synthese"], res["recommandations_globales"]),
                         ("Tunis sous tension.", ["Anticiper."]))
        self.assertFalse(res["appel_gemini"])


class ErreurGeminiTests(BaseIATest):
    def test_le_score_python_reste_disponible_si_gemini_echoue(self):
        for i in range(2):
            self.demande(self.nouveau_commerce(f"E{i}", self.tunis, f"a{i}", 36.7 + i / 100, 10.3),
                         [(self.sucre, 250)])
        self.gemini((503, {"error": {"status": "UNAVAILABLE"}}), (503, {}), (503, {}))
        res = services.analyser_comportements(self.admin, Role.ADMIN)
        self.assertFalse(res["ia_disponible"])
        self.assertTrue(res["erreur"]["message"])
        self.assertEqual({l["origine"] for l in res["lignes"]}, {"REGLES"})
        self.assertEqual([l["score_regles"] for l in res["lignes"]], [50, 50])
        self.assertEqual(res["synthese"], "")

from django.test import SimpleTestCase

from ia import schemas


def evaluation(**kw):
    base = {"risk_level": "MOYEN", "score": 55, "summary": "Résumé.",
            "reasons": ["motif"], "recommendations": ["vérifier"]}
    base.update(kw)
    return base


class NiveauTests(SimpleTestCase):
    def test_synonymes_et_accents(self):
        for brut, attendu in [("faible", "FAIBLE"), ("Moyenne", "MOYEN"), ("MEDIUM", "MOYEN"),
                              ("Élevé", "ELEVE"), ("high", "ELEVE"), ("critique", "CRITIQUE"), ("Critical", "CRITIQUE")]:
            self.assertEqual(schemas.normaliser_niveau(brut), attendu)

    def test_niveau_inconnu_refuse(self):
        for brut in ("", None, "catastrophique", 3):
            with self.assertRaises(ValueError):
                schemas.normaliser_niveau(brut)

    def test_niveau_pour_score_et_alignement(self):
        self.assertEqual([schemas.niveau_pour_score(s) for s in (0, 29, 30, 59, 60, 84, 85, 100)],
                         ["FAIBLE", "FAIBLE", "MOYEN", "MOYEN", "ELEVE", "ELEVE", "CRITIQUE", "CRITIQUE"])
        self.assertEqual(schemas.aligner_score("ELEVE", 10), 60)
        self.assertEqual(schemas.aligner_score("ELEVE", 99), 84)
        self.assertEqual(schemas.aligner_score("CRITIQUE", 70), 85)
        self.assertEqual(schemas.aligner_score("FAIBLE", 90), 29)
        self.assertEqual(schemas.aligner_score("MOYEN", 45), 45)


class EvaluationTests(SimpleTestCase):
    def test_evaluation_valide(self):
        res = schemas.valider_evaluation(evaluation(score="72.4", risk_level="high"))
        self.assertEqual((res["risk_level"], res["score"]), ("ELEVE", 72))

    def test_score_borne(self):
        self.assertEqual(schemas.valider_evaluation(evaluation(score=250))["score"], 100)
        self.assertEqual(schemas.valider_evaluation(evaluation(score=-4))["score"], 0)

    def test_rejets(self):
        for mauvais in (evaluation(score="abc"), evaluation(score=None), evaluation(score=True),
                        evaluation(score=float("nan")), evaluation(summary="  "),
                        evaluation(risk_level="?"), evaluation(reasons="pas une liste"), "texte", None):
            with self.subTest(mauvais=str(mauvais)[:40]), self.assertRaises(ValueError):
                schemas.valider_evaluation(mauvais)

    def test_textes_nettoyes_et_bornes(self):
        res = schemas.valider_evaluation(evaluation(
            summary="a\x00b   c", reasons=["x" * 1000] + [f"m{i}" for i in range(20)] + [3, None, " "]))
        self.assertEqual(res["summary"], "a b c")
        self.assertEqual(len(res["reasons"]), schemas.MAX_LISTE)
        self.assertEqual(len(res["reasons"][0]), schemas.MAX_PHRASE)

    def test_listes_absentes_acceptees(self):
        res = schemas.valider_evaluation({"risk_level": "FAIBLE", "score": 5, "summary": "ok"})
        self.assertEqual((res["reasons"], res["recommendations"]), ([], []))

    def test_legitimite_deduite_si_absente_ou_inconnue(self):
        self.assertEqual(schemas.valider_demande(evaluation(risk_level="ELEVE"))["legitimacy"], "PEU_PLAUSIBLE")
        self.assertEqual(schemas.valider_demande(evaluation(legitimacy="bizarre"))["legitimacy"], "A_VERIFIER")
        self.assertEqual(schemas.valider_demande(evaluation(legitimacy="a vérifier"))["legitimacy"], "A_VERIFIER")


class LotTests(SimpleTestCase):
    def valider(self, data, refs=("D1", "D2")):
        return schemas.fabriquer_validateur_lot("analyses", refs)(data)

    def test_lot_valide_avec_elements_ignores(self):
        res = self.valider({
            "analyses": [dict(evaluation(), ref="D1"), dict(evaluation(), ref="INCONNU"),
                         dict(evaluation(), ref="D1"), dict(evaluation(score="x"), ref="D2"), "n'importe quoi"],
            "synthese": "Vue d'ensemble", "recommandations_globales": ["r1"],
        })
        self.assertEqual(list(res["elements"]), ["D1"])
        self.assertEqual(res["ignores"], 4)
        self.assertEqual(res["synthese"], "Vue d'ensemble")

    def test_lot_sans_aucun_element_valide_rejete(self):
        with self.assertRaises(ValueError):
            self.valider({"analyses": [dict(evaluation(), ref="ZZ")]})
        with self.assertRaises(ValueError):
            self.valider({"autre": []})
        with self.assertRaises(ValueError):
            self.valider([])

"""Tests du moteur d'analyse (sans base de données).

Lancer :  python manage.py test ressources
"""
import unittest
from datetime import date, timedelta
from decimal import Decimal

from . import analyse
from .analyse import CentreInfo, LotInfo, calculer_alertes_penurie, detecter_incoherences

AUJOURDHUI = date(2026, 12, 1)


def lot(id_lot, quantite, jours=100, type_ressource="Farine", centre=1, nom="Tunis", conforme=True, n=[0]):
    n[0] += 1
    return LotInfo(id=n[0], id_lot=id_lot, centre_id=centre, centre_nom=nom, type_ressource=type_ressource,
                   quantite=Decimal(quantite), date_peremption=AUJOURDHUI + timedelta(days=jours),
                   conforme=conforme)


class AlertesPenurieTests(unittest.TestCase):
    def alertes(self, lots, seuils):
        return calculer_alertes_penurie(lots, seuils, AUJOURDHUI)

    def test_stock_sain_aucune_alerte(self):
        alertes, _ = self.alertes([lot("A", 5000)], {"Farine": 1000})
        self.assertEqual(alertes, [])

    def test_rupture_quand_aucun_lot_utilisable(self):
        lots = [lot("P", 800, jours=-3), lot("N", 500, conforme=False)]
        alertes, _ = self.alertes(lots, {"Farine": 1000})
        self.assertEqual(len(alertes), 1)
        a = alertes[0]
        self.assertEqual((a["niveau"], a["nature"]), ("CRITIQUE", "ACTUELLE"))
        self.assertEqual(a["stock_enregistre"], 1300.0)
        self.assertEqual(a["stock_utilisable"], 0.0)
        self.assertTrue(a["message"].startswith("Rupture de stock"))

    def test_type_sans_aucun_lot_est_en_rupture(self):
        alertes, _ = self.alertes([], {"Sucre": 500})
        self.assertEqual((alertes[0]["niveau"], alertes[0]["stock_utilisable"]), ("CRITIQUE", 0.0))

    def test_niveaux_selon_le_ratio(self):
        cas = {400: "CRITIQUE", 700: "ELEVEE", 1100: "MOYENNE", 1400: "FAIBLE"}
        for quantite, attendu in cas.items():
            alertes, _ = self.alertes([lot("A", quantite)], {"Farine": 1000})
            self.assertEqual(alertes[0]["niveau"], attendu, quantite)

    def test_frontieres_exactes(self):
        # exactement au seuil -> plus « sous le seuil », mais encore à surveiller
        a = self.alertes([lot("A", 1000)], {"Farine": 1000})[0][0]
        self.assertEqual((a["niveau"], a["nature"]), ("MOYENNE", "A_SURVEILLER"))
        # exactement 150 % -> plus d'alerte
        self.assertEqual(self.alertes([lot("A", 1500)], {"Farine": 1000})[0], [])
        # exactement 50 % -> élevée (pas critique)
        a = self.alertes([lot("A", 500)], {"Farine": 1000})[0][0]
        self.assertEqual(a["niveau"], "ELEVEE")

    def test_penurie_prevue_a_cause_des_peremptions(self):
        lots = [lot("BIENTOT", 900, jours=12), lot("LONG", 600, jours=200)]
        a = self.alertes(lots, {"Farine": 1000})[0][0]
        self.assertEqual((a["nature"], a["niveau"]), ("PREVUE", "ELEVEE"))
        self.assertEqual((a["stock_utilisable"], a["stock_projete"]), (1500.0, 600.0))
        self.assertEqual(a["lots_a_risque"][0]["id_lot"], "BIENTOT")
        self.assertEqual(a["lots_a_risque"][0]["jours_restants"], 12)

    def test_une_prevision_n_est_jamais_critique(self):
        lots = [lot("BIENTOT", 5000, jours=5), lot("LONG", 10, jours=200)]
        a = self.alertes(lots, {"Farine": 1000})[0][0]
        self.assertEqual((a["nature"], a["niveau"]), ("PREVUE", "ELEVEE"))

    def test_lot_a_30_jours_pile_n_est_pas_a_risque(self):
        # même règle que le badge « Expire bientôt » : à risque si moins de 30 jours
        a = self.alertes([lot("A", 1200, jours=29), lot("B", 300, jours=30)], {"Farine": 1000})[0][0]
        self.assertEqual([l["id_lot"] for l in a["lots_a_risque"]], ["A"])
        self.assertEqual(a["stock_projete"], 300.0)

    def test_types_normalises_et_sans_seuil(self):
        lots = [lot("A", 100, type_ressource="  farine "), lot("B", 100, type_ressource="Farine"),
                lot("C", 50, type_ressource="Lait")]
        alertes, sans_seuil = self.alertes(lots, {"FARINE": 1000})
        self.assertEqual(alertes[0]["stock_utilisable"], 200.0)
        self.assertEqual(sans_seuil, ["Lait"])

    def test_tri_du_plus_grave_au_moins_grave(self):
        lots = [lot("A", 1400, type_ressource="Semoule"), lot("B", 10, type_ressource="Sucre")]
        alertes, _ = self.alertes(lots, {"Semoule": 1000, "Sucre": 1000})
        self.assertEqual([a["type_ressource"] for a in alertes], ["Sucre", "Semoule"])

    def test_repartition_par_centre(self):
        lots = [lot("A", 100, centre=1, nom="Tunis"), lot("B", 300, centre=2, nom="Sfax")]
        a = self.alertes(lots, {"Farine": 1000})[0][0]
        self.assertEqual([c["centre_nom"] for c in a["centres"]], ["Sfax", "Tunis"])

    def test_resume_par_niveau(self):
        lots = [lot("A", 10, type_ressource="Sucre"), lot("B", 1400, type_ressource="Semoule")]
        alertes, _ = self.alertes(lots, {"Semoule": 1000, "Sucre": 1000})
        r = analyse.resume_par_niveau(alertes)
        self.assertEqual((r["CRITIQUE"], r["FAIBLE"], r["MOYENNE"], r["ELEVEE"], r["total"]), (1, 1, 0, 0, 2))


class IncoherencesTests(unittest.TestCase):
    CENTRES = [CentreInfo(1, "Tunis", Decimal(10000)), CentreInfo(2, "Sfax", Decimal(10000))]

    def detecter(self, lots, centres=None):
        return detecter_incoherences(lots, centres or self.CENTRES, AUJOURDHUI)

    def codes(self, resultats):
        return [r["code"] for r in resultats]

    def test_aucune_incoherence(self):
        self.assertEqual(self.detecter([lot("A", 1000), lot("B", 1200, jours=50)]), [])

    def test_depassement_de_capacite_eleve_puis_critique(self):
        r = self.detecter([lot("A", 11000)])
        self.assertEqual((r[0]["code"], r[0]["niveau"], r[0]["taux"]), ("DEPASSEMENT_CAPACITE", "ELEVEE", 110))
        r = self.detecter([lot("A", 12000)])
        self.assertEqual(r[0]["niveau"], "CRITIQUE")  # exactement 120 %
        self.assertEqual(self.detecter([lot("A", 10000)]), [])  # pile à la capacité : pas de dépassement

    def test_quantite_aberrante_sur_la_mediane_des_autres(self):
        lots = [lot("N1", 1000), lot("N2", 1200), lot("N3", 800), lot("GROS", 12000, centre=2, nom="Sfax")]
        r = [x for x in self.detecter(lots) if x["code"] == "QUANTITE_ABERRANTE"]
        self.assertEqual(len(r), 1)
        self.assertEqual((r[0]["lots"], r[0]["niveau"], r[0]["reference"]), (["GROS"], "ELEVEE", 1000.0))
        self.assertIn("12,0 fois", r[0]["message"])

    def test_quantite_moyennement_aberrante_et_faible(self):
        lots = [lot("N1", 1000), lot("N2", 1000), lot("N3", 1000), lot("X", 6000, centre=2, nom="Sfax")]
        r = [x for x in self.detecter(lots) if x["code"] == "QUANTITE_ABERRANTE"]
        self.assertEqual(r[0]["niveau"], "MOYENNE")
        lots = [lot("N1", 1000), lot("N2", 1000), lot("N3", 1000), lot("PETIT", 50)]
        r = [x for x in self.detecter(lots) if x["code"] == "QUANTITE_ABERRANTE"]
        self.assertEqual((r[0]["lots"], r[0]["niveau"]), (["PETIT"], "FAIBLE"))

    def test_pas_de_comparaison_sans_assez_de_lots(self):
        lots = [lot("N1", 1000), lot("N2", 1000), lot("GROS", 9000, centre=2, nom="Sfax")]
        self.assertNotIn("QUANTITE_ABERRANTE", self.codes(self.detecter(lots)))

    def test_comparaison_par_type_de_ressource(self):
        lots = [lot("F1", 1000), lot("F2", 1000), lot("F3", 1000),
                lot("H1", 9000, type_ressource="Huile", centre=2, nom="Sfax")]
        self.assertNotIn("QUANTITE_ABERRANTE", self.codes(self.detecter(lots)))

    def test_double_saisie(self):
        lots = [lot("A", 1500, jours=60), lot("B", 1500, jours=60), lot("C", 1500, jours=61)]
        r = [x for x in self.detecter(lots) if x["code"] == "DOUBLE_SAISIE"]
        self.assertEqual(len(r), 1)
        self.assertEqual((r[0]["lots"], r[0]["valeur"]), (["A", "B"], 3000.0))

    def test_meme_quantite_dans_deux_centres_n_est_pas_un_doublon(self):
        lots = [lot("A", 1500, jours=60), lot("B", 1500, jours=60, centre=2, nom="Sfax")]
        self.assertNotIn("DOUBLE_SAISIE", self.codes(self.detecter(lots)))

    def test_volume_non_utilisable(self):
        lots = [lot("OK", 700), lot("PERIME", 200, jours=-1, type_ressource="Lait"),
                lot("NC", 100, conforme=False, type_ressource="Sucre")]
        r = [x for x in self.detecter(lots) if x["code"] == "VOLUME_NON_UTILISABLE"]
        self.assertEqual((r[0]["niveau"], r[0]["taux"], sorted(r[0]["lots"])), ("MOYENNE", 30, ["NC", "PERIME"]))
        lots = [lot("OK", 400), lot("PERIME", 600, jours=-1, type_ressource="Lait")]
        r = [x for x in self.detecter(lots) if x["code"] == "VOLUME_NON_UTILISABLE"]
        self.assertEqual(r[0]["niveau"], "ELEVEE")

    def test_sous_le_seuil_de_20_pour_cent_rien_a_signaler(self):
        lots = [lot("OK", 900), lot("PERIME", 100, jours=-1, type_ressource="Lait")]
        self.assertNotIn("VOLUME_NON_UTILISABLE", self.codes(self.detecter(lots)))

    def test_tri_par_gravite(self):
        lots = [lot("A", 13000), lot("B", 500, jours=-1, type_ressource="Lait", centre=2, nom="Sfax")]
        r = self.detecter(lots)
        self.assertEqual(r[0]["niveau"], "CRITIQUE")

    def test_les_regles_expliquees_correspondent_aux_codes(self):
        codes = {r["code"] for r in analyse.REGLES_INCOHERENCES}
        self.assertEqual(codes, {"DEPASSEMENT_CAPACITE", "QUANTITE_ABERRANTE", "DOUBLE_SAISIE",
                                 "VOLUME_NON_UTILISABLE"})


if __name__ == "__main__":
    unittest.main()
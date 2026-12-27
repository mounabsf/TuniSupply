"""Calculs déterministes : demande normale, dépassement, stock insuffisant, répétitions, pénurie…"""
from ia import indicateurs, services
from demandes.models import StatutDemande

from .base import BaseIATest


class EvaluationDemandeTests(BaseIATest):
    def evaluer(self, demande):
        return indicateurs.evaluer_demandes([demande])[demande.pk]

    def codes(self, ev):
        return {s["code"] for s in ev["signaux"]}

    def test_demande_normale(self):
        ev = self.evaluer(self.demande(self.commerce, [(self.sucre, 40)]))
        self.assertEqual((ev["niveau_regles"], ev["score_regles"]), ("FAIBLE", 0))
        self.assertEqual(ev["signaux"], [])
        # une donnée absente est signalée, jamais inventée
        self.assertTrue(any("Aucun historique" in m for m in ev["donnees_manquantes"]))
        self.assertTrue(any("Stock du commerce non déclaré" in m for m in ev["donnees_manquantes"]))

    def test_quantite_au_dessus_du_plafond(self):
        for quantite, points, niveau in [(120, 20, "FAIBLE"), (160, 35, "MOYEN"), (250, 50, "MOYEN")]:
            with self.subTest(quantite=quantite):
                # un commerce neuf à chaque cas : sinon l'historique s'accumule entre les cas
                commerce = self.nouveau_commerce(f"Commerce {quantite}", self.tunis, "adresse", 36.9, 10.1)
                ev = self.evaluer(self.demande(commerce, [(self.sucre, quantite)]))
                self.assertIn("DEPASSEMENT_PLAFOND", self.codes(ev))
                self.assertEqual((ev["score_regles"], ev["niveau_regles"]), (points, niveau))
        signal = ev["signaux"][0]
        self.assertEqual(ev["lignes"][0]["ratio_plafond"], 2.5)
        self.assertIn("250", signal["detail"])
        self.assertEqual(signal["gravite"], "ALERTE")

    def test_quantite_egale_au_plafond_sans_signal(self):
        ev = self.evaluer(self.demande(self.commerce, [(self.sucre, 100)]))
        self.assertNotIn("DEPASSEMENT_PLAFOND", self.codes(ev))

    def test_plafond_invalide_signale_comme_donnee_manquante(self):
        self.sucre.plafond_ministere = 0
        self.sucre.save()
        ev = self.evaluer(self.demande(self.commerce, [(self.sucre, 500)]))
        self.assertEqual(ev["score_regles"], 0)
        self.assertTrue(any("Plafond officiel absent" in m for m in ev["donnees_manquantes"]))
        self.assertIsNone(ev["lignes"][0]["plafond"])

    def test_stock_central_insuffisant_signale_sans_points(self):
        self.lot_central("Sucre", 50)
        self.demande(self.commerce_sfax, [(self.sucre, 90)])
        ev = self.evaluer(self.demande(self.commerce, [(self.sucre, 90)]))
        signal = next(s for s in ev["signaux"] if s["code"] == "STOCK_CENTRAL_INSUFFISANT")
        self.assertEqual(signal["points"], 0)
        self.assertEqual(ev["lignes"][0]["stock_central_disponible"], 50.0)
        self.assertEqual(ev["lignes"][0]["demande_nationale_en_attente"], 180.0)

    def test_lots_perimes_ou_non_conformes_ne_comptent_pas(self):
        self.lot_central("Sucre", 100, jours_validite=-5)
        self.lot_central("Sucre", 100, conforme=False)
        self.lot_central("Sucre", 30)
        ev = self.evaluer(self.demande(self.commerce, [(self.sucre, 10)]))
        self.assertEqual(ev["lignes"][0]["stock_central_disponible"], 30.0)

    def test_produit_sans_lot_central_non_invente(self):
        ev = self.evaluer(self.demande(self.commerce, [(self.sucre, 10)]))
        self.assertIsNone(ev["lignes"][0]["stock_central_disponible"])
        self.assertTrue(any("Aucun lot central enregistré" in m for m in ev["donnees_manquantes"]))

    def test_demandes_repetees(self):
        for jours in (9, 6, 3):
            self.demande(self.commerce, [(self.sucre, 60)], jours=jours)
        ev = self.evaluer(self.demande(self.commerce, [(self.sucre, 60)]))
        self.assertEqual(self.codes(ev), {"FREQUENCE_ELEVEE", "CUMUL_30J"})
        self.assertEqual(ev["historique"]["demandes_14j"], 4)
        self.assertEqual((ev["score_regles"], ev["niveau_regles"]), (30, "MOYEN"))

    def test_une_seule_demande_ne_declenche_pas_le_cumul(self):
        ev = self.evaluer(self.demande(self.commerce, [(self.sucre, 90)]))
        self.assertNotIn("CUMUL_30J", self.codes(ev))

    def test_les_demandes_annulees_ne_comptent_pas(self):
        for jours in (9, 6, 3):
            self.demande(self.commerce, [(self.sucre, 60)], statut=StatutDemande.ANNULEE, jours=jours)
        ev = self.evaluer(self.demande(self.commerce, [(self.sucre, 60)]))
        self.assertEqual(ev["signaux"], [])

    def test_comportement_suspect_combine(self):
        for jours in (8, 6, 4, 2):
            self.demande(self.commerce, [(self.sucre, 150)], jours=jours)
        self.signalement(self.commerce)
        self.signalement(self.commerce)
        ev = self.evaluer(self.demande(self.commerce, [(self.sucre, 250)]))
        self.assertEqual((ev["niveau_regles"], ev["score_regles"]), ("CRITIQUE", 100))
        self.assertTrue({"DEPASSEMENT_PLAFOND", "CUMUL_30J", "FREQUENCE_ELEVEE",
                         "ANOMALIES_LIEES"} <= self.codes(ev))
        # trié du signal le plus lourd au plus léger
        points = [s["points"] for s in ev["signaux"]]
        self.assertEqual(points, sorted(points, reverse=True))

    def test_ecart_avec_les_autres_commerces(self):
        self.historique_pairs(self.sucre, quantite=20, nb=3)
        ev = self.evaluer(self.demande(self.commerce, [(self.sucre, 100)]))
        self.assertIn("ECART_PAIRS", self.codes(ev))
        self.assertEqual(ev["lignes"][0]["mediane_pairs"], 20.0)
        self.assertEqual(ev["lignes"][0]["nb_pairs"], 3)

    def test_comparaison_impossible_avec_trop_peu_de_pairs(self):
        self.historique_pairs(self.sucre, quantite=20, nb=2)
        ev = self.evaluer(self.demande(self.commerce, [(self.sucre, 100)]))
        self.assertNotIn("ECART_PAIRS", self.codes(ev))
        self.assertTrue(any("Comparaison avec les autres commerces impossible" in m
                            for m in ev["donnees_manquantes"]))

    def test_stock_deja_eleve_dans_le_commerce(self):
        self.stock(self.commerce, self.sucre, 150)
        ev = self.evaluer(self.demande(self.commerce, [(self.sucre, 40)]))
        self.assertIn("STOCK_COMMERCE_ELEVE", self.codes(ev))
        self.assertEqual(ev["lignes"][0]["stock_commerce"], 150.0)

    def test_anomalies_autres_que_stockage_ou_prix_sans_points(self):
        self.signalement(self.commerce, "PRODUIT_PERIME")
        ev = self.evaluer(self.demande(self.commerce, [(self.sucre, 40)]))
        self.assertNotIn("ANOMALIES_LIEES", self.codes(ev))
        self.assertEqual(ev["historique"]["anomalies_90j"], {"PRODUIT_PERIME": 1})

    def test_demande_sans_ligne(self):
        ev = self.evaluer(self.demande(self.commerce, []))
        self.assertEqual(ev["score_regles"], 0)
        self.assertTrue(any("aucune ligne" in m for m in ev["donnees_manquantes"]))

    def test_demande_annulee_reste_dans_son_propre_historique(self):
        demande = self.demande(self.commerce, [(self.sucre, 250)], statut=StatutDemande.ANNULEE)
        ev = self.evaluer(demande)
        self.assertEqual(ev["lignes"][0]["cumul_30j"], 250.0)

    def test_evaluation_de_plusieurs_demandes_en_un_chargement(self):
        demandes = [self.demande(self.commerce, [(self.sucre, 40)]),
                    self.demande(self.commerce_sfax, [(self.huile, 200)])]
        with self.assertNumQueries(7):
            evaluations = indicateurs.evaluer_demandes(demandes)
        self.assertEqual(evaluations[demandes[1].pk]["niveau_regles"], "MOYEN")


class EvaluationPenurieTests(BaseIATest):
    def test_aucune_donnee_aucune_cellule(self):
        resultat = indicateurs.evaluer_penurie()
        self.assertEqual(resultat["cellules"], [])
        self.assertTrue(resultat["limites"])
        # les coordonnées viennent des commerces réels, jamais inventées
        tunis = next(g for g in resultat["gouvernorats"] if g["gouvernorat"] == "Tunis")
        self.assertAlmostEqual(tunis["latitude"], (36.80 + 36.81 + 36.82 + 36.83) / 4, places=4)
        self.assertIsNone(tunis["niveau_regles"])

    def test_risque_eleve_par_gouvernorat(self):
        self.lot_central("Sucre", 100)
        self.stock(self.commerce, self.sucre, 5, seuil=10)
        self.stock(self.paires[0], self.sucre, 8, seuil=10)
        self.demande(self.commerce, [(self.sucre, 200)])
        self.demande(self.paires[0], [(self.sucre, 100)])
        resultat = indicateurs.evaluer_penurie(gouvernorat="Tunis")
        cellule = resultat["cellules"][0]
        self.assertEqual((cellule["gouvernorat"], cellule["produit"]), ("Tunis", "Sucre"))
        self.assertEqual({s["code"] for s in cellule["signaux"]},
                         {"STOCK_CRITIQUE", "TENSION_LOCALE", "COUVERTURE_CENTRALE"})
        self.assertEqual(cellule["niveau_regles"], "ELEVE")
        self.assertEqual(cellule["couverture_centrale"], 0.33)
        self.assertEqual(cellule["nb_commerces_stock_critique"], 2)
        self.assertEqual(cellule["demande_en_attente"], 300.0)

    def test_gouvernorat_sans_stock_declare(self):
        self.demande(self.commerce_sfax, [(self.huile, 40)])
        cellule = indicateurs.evaluer_penurie()["cellules"][0]
        self.assertIn("STOCK_NON_DECLARE", {s["code"] for s in cellule["signaux"]})
        self.assertTrue(any("Aucun lot central" in m for m in cellule["donnees_manquantes"]))
        self.assertIsNone(cellule["couverture_centrale"])

    def test_stock_critique_sans_demande_est_evalue(self):
        self.stock(self.commerce_sfax, self.huile, 2, seuil=5)
        cellule = indicateurs.evaluer_penurie()["cellules"][0]
        # 100 % des commerces ayant déclaré un stock sont en stock critique -> 30 points
        self.assertEqual((cellule["produit"], cellule["score_regles"], cellule["niveau_regles"]),
                         ("Huile", 30, "MOYEN"))
        self.assertEqual(cellule["demande_en_attente"], 0.0)

    def test_une_minorite_de_stocks_critiques_reste_faible(self):
        autres = [self.commerce, *self.paires]
        for commerce in autres[:3]:
            self.stock(commerce, self.huile, 100, seuil=5)
        self.stock(autres[3], self.huile, 1, seuil=5)           # 1 commerce sur 4 : 25 % -> 20 points
        cellule = indicateurs.evaluer_penurie()["cellules"][0]
        self.assertEqual((cellule["score_regles"], cellule["niveau_regles"]), (20, "FAIBLE"))

    def test_filtres_et_incidents(self):
        self.lot_central("Sucre", 500)
        self.demande(self.commerce, [(self.sucre, 50)])
        self.demande(self.commerce_sfax, [(self.sucre, 50)])
        for _ in range(3):
            self.signalement(self.commerce)
        sfax = indicateurs.evaluer_penurie(gouvernorat="Sfax")
        self.assertEqual([c["gouvernorat"] for c in sfax["cellules"]], ["Sfax"])
        tunis = indicateurs.evaluer_penurie(gouvernorat="Tunis", produit_id=self.sucre.pk)["cellules"][0]
        self.assertIn("INCIDENTS_REGION", {s["code"] for s in tunis["signaux"]})
        self.assertEqual(indicateurs.evaluer_penurie(produit_id=self.huile.pk)["cellules"], [])

    def test_le_stock_central_n_est_jamais_attribue_a_une_region(self):
        self.lot_central("Sucre", 100)
        self.demande(self.commerce, [(self.sucre, 20)])
        cellule = indicateurs.evaluer_penurie()["cellules"][0]
        self.assertEqual(cellule["stock_central_disponible"], 100.0)   # national
        self.assertTrue(any("national" in l for l in indicateurs.evaluer_penurie()["limites"]))
        self.assertTrue(services.options_filtres()["gouvernorats"])

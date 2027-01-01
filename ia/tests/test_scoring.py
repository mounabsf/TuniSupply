"""Scoring déterministe : signaux explicables, données manquantes, double comptage, recalcul."""
from datetime import timedelta

from django.utils import timezone

from anomalies.models import SignalementAnomalie, TypeAnomalie
from ia import indicateurs, services

from .base import BaseIATest


class ScoringTests(BaseIATest):
    def ev(self, demande):
        return indicateurs.evaluer_demandes([demande])[demande.pk]

    def codes(self, ev):
        return [s["code"] for s in ev["signaux"]]

    def commerce_neuf(self, nom="Commerce neuf"):
        return self.nouveau_commerce(nom, self.tunis, "adresse", 36.9, 10.1)

    # ---- signaux explicables
    def test_signal_depassement_complet(self):
        ev = self.ev(self.demande(self.commerce_neuf(), [(self.sucre, 160)]))
        s = next(s for s in ev["signaux"] if s["code"] == "DEPASSEMENT_PLAFOND")
        self.assertEqual((s["valeur_observee"], s["valeur_reference"], s["points"]), (160.0, 100.0, 35))
        self.assertEqual(s["donnees"], {"ratio": 1.6, "quantite_depassee": 60.0})
        self.assertTrue(s["libelle"] and s["detail"] and s["gravite"])
        ligne = ev["lignes"][0]
        self.assertEqual((ligne["quantite_depassee"], ligne["ratio_plafond"]), (60.0, 1.6))

    def test_sous_plafond_et_egal_au_plafond_pas_de_depassement(self):
        for quantite in (40, 100):
            with self.subTest(quantite=quantite):
                ev = self.ev(self.demande(self.commerce_neuf(f"C{quantite}"), [(self.sucre, quantite)]))
                self.assertNotIn("DEPASSEMENT_PLAFOND", self.codes(ev))
                self.assertEqual(ev["lignes"][0]["quantite_depassee"], 0.0)

    def test_plafond_nul_ou_negatif_sans_division_ni_points(self):
        for plafond in (0, -5):  # la colonne est NOT NULL en base
            with self.subTest(plafond=plafond):
                self.sucre.plafond_ministere = plafond
                self.sucre.save()
                ev = self.ev(self.demande(self.commerce_neuf(f"P{plafond}"), [(self.sucre, 500)]))
                self.assertEqual(ev["score_regles"], 0)
                self.assertIsNone(ev["lignes"][0]["ratio_plafond"])
                self.assertIsNone(ev["lignes"][0]["quantite_depassee"])
                self.assertTrue(any("Plafond officiel absent" in m for m in ev["donnees_manquantes"]))

    # ---- données manquantes : jamais inventées, jamais des points
    def test_stock_absent_ni_points_ni_valeur_inventee(self):
        ev = self.ev(self.demande(self.commerce_neuf(), [(self.sucre, 40)]))
        self.assertIsNone(ev["lignes"][0]["stock_commerce"])
        self.assertNotIn("STOCK_COMMERCE_ELEVE", self.codes(ev))
        self.assertTrue(any("Stock du commerce non déclaré" in m for m in ev["donnees_manquantes"]))

    def test_stock_superieur_au_plafond(self):
        commerce = self.commerce_neuf()
        self.stock(commerce, self.sucre, 150)
        ev = self.ev(self.demande(commerce, [(self.sucre, 40)]))
        s = next(s for s in ev["signaux"] if s["code"] == "STOCK_COMMERCE_ELEVE")
        self.assertEqual((s["valeur_observee"], s["valeur_reference"]), (150.0, 100.0))

    def test_stock_a_zero_est_une_valeur_declaree_pas_un_manque(self):
        commerce = self.commerce_neuf()
        self.stock(commerce, self.sucre, 0)
        ev = self.ev(self.demande(commerce, [(self.sucre, 40)]))
        self.assertEqual(ev["lignes"][0]["stock_commerce"], 0.0)
        self.assertFalse(any("Stock du commerce non déclaré" in m for m in ev["donnees_manquantes"]))

    def test_historique_insuffisant_et_pairs_insuffisants(self):
        ev = self.ev(self.demande(self.commerce_neuf(), [(self.sucre, 300)]))
        self.assertTrue(any("Aucun historique" in m for m in ev["donnees_manquantes"]))
        self.assertTrue(any("Comparaison avec les autres commerces impossible" in m
                            for m in ev["donnees_manquantes"]))
        self.assertNotIn("ECART_PAIRS", self.codes(ev))
        self.assertIsNone(ev["lignes"][0]["mediane_pairs"])

    # ---- signalements
    def test_aucun_signalement_aucun_point(self):
        ev = self.ev(self.demande(self.commerce_neuf(), [(self.sucre, 40)]))
        self.assertEqual(ev["historique"]["anomalies_90j"], {})
        self.assertNotIn("ANOMALIES_LIEES", self.codes(ev))

    def test_signalements_recents_comptent_et_anciens_non(self):
        commerce = self.commerce_neuf()
        ancien = self.signalement(commerce)
        SignalementAnomalie.objects.filter(pk=ancien.pk).update(
            date_signalement=timezone.now() - timedelta(days=indicateurs.JOURS_ANOMALIES + 30))
        demande = self.demande(commerce, [(self.sucre, 40)])
        self.assertNotIn("ANOMALIES_LIEES", self.codes(self.ev(demande)))
        self.signalement(commerce)
        s = next(s for s in self.ev(demande)["signaux"] if s["code"] == "ANOMALIES_LIEES")
        self.assertEqual((s["points"], s["valeur_observee"]), (15, 1.0))

    def test_autre_et_produit_perime_ne_sont_pas_une_fraude(self):
        commerce = self.commerce_neuf()
        self.signalement(commerce, TypeAnomalie.AUTRE)
        self.signalement(commerce, TypeAnomalie.PRODUIT_PERIME)
        ev = self.ev(self.demande(commerce, [(self.sucre, 40)]))
        self.assertEqual(ev["score_regles"], 0)
        self.assertNotIn("ANOMALIES_LIEES", self.codes(ev))

    def test_une_anomalie_n_est_comptee_qu_une_fois(self):
        commerce = self.commerce_neuf()
        self.signalement(commerce)
        # deux produits dans la même demande : les points d'anomalie ne sont pas multipliés
        ev = self.ev(self.demande(commerce, [(self.sucre, 40), (self.huile, 20)]))
        self.assertEqual(self.codes(ev).count("ANOMALIES_LIEES"), 1)
        self.assertEqual(ev["score_regles"], 15)

    # ---- plusieurs produits
    def test_plusieurs_produits_le_pire_produit_compte_une_fois(self):
        ev = self.ev(self.demande(self.commerce_neuf(), [(self.sucre, 250), (self.huile, 80)]))
        self.assertEqual(self.codes(ev).count("DEPASSEMENT_PLAFOND"), 2)
        # sucre 2,5x = 50 pts ; huile 1,6x = 35 pts : seul le plus grave entre dans le score
        self.assertEqual(ev["score_regles"], 50)
        self.assertEqual({l["produit"] for l in ev["lignes"]}, {"Sucre", "Huile"})

    # ---- bornes, déterminisme, recalcul
    def test_score_borne_entre_0_et_100(self):
        commerce = self.commerce_neuf()
        for _ in range(6):
            self.demande(commerce, [(self.sucre, 400)], jours=1)
        self.signalement(commerce)
        self.signalement(commerce)
        self.stock(commerce, self.sucre, 500)
        ev = self.ev(self.demande(commerce, [(self.sucre, 400)]))
        self.assertEqual(ev["score_regles"], 100)
        self.assertEqual(ev["niveau_regles"], "CRITIQUE")

    def test_memes_donnees_memes_resultats(self):
        demande = self.demande(self.commerce_neuf(), [(self.sucre, 160)])
        self.assertEqual(self.ev(demande), self.ev(demande))

    def test_score_recalcule_apres_mise_a_jour_du_stock(self):
        commerce = self.commerce_neuf()
        demande = self.demande(commerce, [(self.sucre, 40)])
        stock = self.stock(commerce, self.sucre, 10)
        self.assertEqual(self.ev(demande)["score_regles"], 0)
        stock.quantite = 150
        stock.save()
        self.assertEqual(self.ev(demande)["score_regles"], 15)
        stock.quantite = 10
        stock.save()
        self.assertEqual(self.ev(demande)["score_regles"], 0)

    def test_liste_expose_quantite_depassee_et_stock(self):
        commerce = self.commerce_neuf()
        self.demande(commerce, [(self.sucre, 160)])
        ligne = services.lister_comportements("ADMIN")["lignes"][0]
        produit = ligne["produits"][0]
        self.assertEqual((produit["quantite_depassee"], produit["stock_commerce"]), (60.0, None))

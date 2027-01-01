"""Section « fournisseurs » du tableau de bord : chiffres réels, jamais inventés."""
from datetime import date

from django.test import SimpleTestCase, TestCase

from dashboard.registry import Contexte
from fournisseurs.dashboard_stats import stats_fournisseurs
from fournisseurs.models import Fournisseur, Livraison

S = Fournisseur.Statut


class StatsFournisseursTests(TestCase):
    def stats(self):
        return stats_fournisseurs(Contexte(user=None, role="ADMIN", perso=False, commerces=None))

    def kpi(self, stats, label):
        return next(k for k in stats["kpis"] if k["label"] == label)

    def nouveau(self, nom, statut=S.ACTIF, zone="Tunis", **kw):
        return Fournisseur.objects.create(nom=nom, zone_couverte=zone, capacite_livraison=100, statut=statut, **kw)

    def test_aucun_fournisseur_aucune_donnee_inventee(self):
        stats = self.stats()
        self.assertEqual([k["valeur"] for k in stats["kpis"]], [0, 0, 0, 0])
        self.assertTrue(all(not g["items"] for g in stats["graphiques"]))

    def test_comptages_par_statut_et_archives_exclus(self):
        self.nouveau("A"); self.nouveau("B")
        self.nouveau("C", S.INACTIF)
        self.nouveau("D", S.SUSPENDU); self.nouveau("E", S.SOUS_SURVEILLANCE)
        self.nouveau("Archivé", S.INACTIF, est_archive=True)
        stats = self.stats()
        self.assertEqual(self.kpi(stats, "Fournisseurs")["valeur"], 5)
        self.assertEqual(self.kpi(stats, "Fournisseurs")["detail"], "1 archivé(s)")
        self.assertEqual(self.kpi(stats, "Actifs")["valeur"], 2)
        self.assertEqual(self.kpi(stats, "Inactifs")["valeur"], 1)
        self.assertEqual(self.kpi(stats, "À surveiller")["valeur"], 2)
        anneau = stats["graphiques"][0]
        self.assertEqual(sum(i["value"] for i in anneau["items"]), 5)

    def test_repartition_par_zone(self):
        self.nouveau("A", zone="Sfax"); self.nouveau("B", zone="Sfax"); self.nouveau("C", zone="Tunis")
        barres = self.stats()["graphiques"][1]["items"]
        self.assertEqual(barres[0], {"label": "Sfax", "value": 2})

    def test_ponctualite_seulement_avec_des_livraisons(self):
        f = self.nouveau("A")
        self.assertNotIn("Livraisons ponctuelles", [k["label"] for k in self.stats()["kpis"]])
        for ponctuel in (True, True, True, False):
            Livraison.objects.create(fournisseur=f, date_livraison=date.today(), quantite_livree=10, ponctuel=ponctuel)
        k = self.kpi(self.stats(), "Livraisons ponctuelles")
        self.assertEqual((k["valeur"], k["suffixe"]), (75, " %"))


class EnregistrementTests(SimpleTestCase):
    def test_section_decouverte_par_le_tableau_de_bord(self):
        from dashboard.registry import _SECTIONS
        self.assertIn("fournisseurs", _SECTIONS)
        self.assertIn("intelligence", _SECTIONS)

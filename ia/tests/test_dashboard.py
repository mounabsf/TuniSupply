"""Section « intelligence » du tableau de bord : données réelles, aucun appel Gemini."""
from unittest import mock

from comptes.models import Role
from dashboard.registry import Contexte
from ia import gemini_client
from ia.dashboard_stats import stats_intelligence
from ia.models import AnalyseIA

from .base import BaseIATest


class StatsIntelligenceTests(BaseIATest):
    def stats(self, role=Role.ADMIN):
        return stats_intelligence(Contexte(user=self.admin, role=role, perso=False, commerces=None))

    def kpi(self, stats, label):
        return next(k for k in stats["kpis"] if k["label"] == label)

    def test_commerces_zones_et_aucune_analyse(self):
        stats = self.stats()
        self.assertEqual(self.kpi(stats, "Commerces géolocalisés")["valeur"], 5)       # 5 commerces avec GPS
        self.assertEqual(self.kpi(stats, "Zones géographiques")["valeur"], 2)
        analyses = self.kpi(stats, "Analyses Gemini")
        self.assertEqual(analyses["valeur"], 0)
        self.assertIn("aucune analyse", analyses["detail"])

    def test_commerce_sans_gps_non_compte_comme_geolocalise(self):
        self.commerce.latitude = None
        self.commerce.save()
        self.assertEqual(self.kpi(self.stats(), "Commerces géolocalisés")["valeur"], 4)

    def test_risque_des_demandes_en_attente(self):
        self.demande(self.commerce, [(self.sucre, 250)])
        self.demande(self.commerce_sfax, [(self.sucre, 40)])
        stats = self.stats()
        self.assertEqual(self.kpi(stats, "Demandes à risque")["valeur"], 1)
        anneau = stats["graphiques"][0]
        self.assertEqual({i["label"]: i["value"] for i in anneau["items"]}, {"Moyen": 1, "Faible": 1})

    def test_derniere_analyse_et_aucun_appel_gemini(self):
        demande = self.demande(self.commerce, [(self.sucre, 250)])
        AnalyseIA.objects.create(type_analyse="COMPORTEMENT", demande=demande, niveau_regles="MOYEN",
                                 score_regles=50, niveau="MOYEN", score=50, empreinte="e" * 64, resultat={})
        with mock.patch.object(gemini_client, "_requete_http") as reseau:
            stats = self.stats()
        reseau.assert_not_called()
        analyses = self.kpi(stats, "Analyses Gemini")
        self.assertEqual(analyses["valeur"], 1)
        self.assertIn("dernière", analyses["detail"])
        self.assertEqual(stats["graphiques"][1]["items"], [{"label": "Comportement potentiellement spéculatif", "value": 1}])

    def test_le_commercant_ne_recoit_rien(self):
        self.assertEqual(self.stats(Role.COMMERCANT), {})

    def test_api_dashboard_contient_les_deux_sections(self):
        self.client.force_login(self.admin)
        r = self.client.get("/api/dashboard/")
        self.assertEqual(r.status_code, 200, r.content[:300])
        sections = {s["cle"]: s for s in r.json()["sections"]}
        self.assertTrue(sections["fournisseurs"]["kpis"])
        self.assertTrue(sections["intelligence"]["kpis"])

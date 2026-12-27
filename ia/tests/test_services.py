"""Services IA avec Gemini simulé : fusion, cache, mode dégradé, anonymisation, lots, historique."""
from django.test import override_settings

from comptes.models import Role
from demandes.models import StatutDemande
from ia import services
from ia.models import AnalyseIA, TypeAnalyse

from .base import CLE_FACTICE, BaseIATest, evaluation_ia, reponse_gemini


class AnalyseDemandeTests(BaseIATest):
    def analyser(self, demande, **kw):
        return services.analyser_demande(demande, self.admin, Role.ADMIN, **kw)

    def demande_eleve(self):
        """Demande dont les règles donnent ELEVE (score 65 : dépassement 50 + fréquence 15 ; le cumul
        concerne la même quantité que le dépassement et n'est plus compté deux fois)."""
        for jours in (8, 6, 4):
            self.demande(self.commerce, [(self.sucre, 150)], jours=jours)
        return self.demande(self.commerce, [(self.sucre, 250)])

    def test_analyse_enregistree(self):
        faux = self.gemini(evaluation_ia("MOYEN", 45, legitimacy="A_VERIFIER"))
        vue = self.analyser(self.demande(self.commerce, [(self.sucre, 160)]))
        self.assertTrue(vue["ia_disponible"])
        self.assertEqual(vue["analyse"]["niveau"], "MOYEN")
        self.assertEqual((vue["analyse"]["score"], vue["analyse"]["legitimite"]), (45, "A_VERIFIER"))
        self.assertEqual(vue["analyse"]["modele"], "modele-test")
        self.assertEqual(vue["analyse"]["cree_par"], "admin_t")
        self.assertEqual(AnalyseIA.objects.count(), 1)
        self.assertEqual(faux.call_count, 1)

    def test_l_ia_ne_peut_pas_descendre_sous_les_regles(self):
        self.gemini(evaluation_ia("FAIBLE", 5))
        vue = self.analyser(self.demande_eleve())
        self.assertEqual(vue["indicateurs"]["niveau_regles"], "ELEVE")
        self.assertEqual((vue["analyse"]["niveau"], vue["analyse"]["score"]), ("ELEVE", 65))
        self.assertTrue(vue["analyse"]["releve_par_regles"])

    def test_l_ia_peut_relever_le_niveau(self):
        self.gemini(evaluation_ia("ELEVE", 70))
        vue = self.analyser(self.demande(self.commerce, [(self.sucre, 40)]))
        self.assertEqual(vue["indicateurs"]["niveau_regles"], "FAIBLE")
        self.assertEqual((vue["analyse"]["niveau"], vue["analyse"]["score"]), ("ELEVE", 70))
        self.assertFalse(vue["analyse"]["releve_par_regles"])

    def test_score_ramene_dans_la_plage_du_niveau(self):
        self.gemini(evaluation_ia("MOYEN", 95))
        vue = self.analyser(self.demande(self.commerce, [(self.sucre, 160)]))
        self.assertEqual(vue["analyse"]["score"], 59)

    def test_cache_pour_les_memes_faits(self):
        faux = self.gemini(evaluation_ia(), evaluation_ia("ELEVE", 80))
        demande = self.demande(self.commerce, [(self.sucre, 160)])
        premiere = self.analyser(demande)
        deuxieme = self.analyser(demande)
        self.assertFalse(premiere["depuis_cache"])
        self.assertTrue(deuxieme["depuis_cache"])
        self.assertEqual(faux.call_count, 1)
        forcee = self.analyser(demande, forcer=True)
        self.assertFalse(forcee["depuis_cache"])
        self.assertEqual(faux.call_count, 2)

    def test_analyse_perimee_quand_les_donnees_changent(self):
        faux = self.gemini(evaluation_ia(), evaluation_ia())
        demande = self.demande(self.commerce, [(self.sucre, 160)])
        self.analyser(demande)
        self.assertTrue(services.consulter_demande(demande, Role.ADMIN)["analyse"]["a_jour"])
        self.demande(self.commerce, [(self.sucre, 30)], jours=2)         # nouvelle donnée d'historique
        self.assertFalse(services.consulter_demande(demande, Role.ADMIN)["analyse"]["a_jour"])
        self.analyser(demande)                                             # recalculée, pas servie du cache
        self.assertEqual(faux.call_count, 2)

    def test_consulter_ne_contacte_jamais_gemini(self):
        faux = self.gemini()
        vue = services.consulter_demande(self.demande(self.commerce, [(self.sucre, 160)]), Role.ADMIN)
        self.assertIsNone(vue["analyse"])
        self.assertTrue(vue["indicateurs"]["signaux"])
        faux.assert_not_called()

    # ---- mode dégradé : l'application continue sans l'IA ----
    def verifier_degrade(self, vue, code):
        self.assertFalse(vue["ia_disponible"])
        self.assertEqual(vue["erreur"]["code"], code)
        self.assertTrue(vue["erreur"]["message"])
        self.assertEqual(vue["indicateurs"]["niveau_regles"], "MOYEN")       # les règles répondent quand même
        self.assertIsNone(vue["analyse"])
        self.assertEqual(AnalyseIA.objects.count(), 0)                        # un échec n'est pas enregistré

    @override_settings(GEMINI_API_KEY="")
    def test_cle_absente(self):
        faux = self.gemini()
        self.verifier_degrade(self.analyser(self.demande(self.commerce, [(self.sucre, 160)])), "CLE_ABSENTE")
        faux.assert_not_called()

    def test_cle_incorrecte(self):
        self.gemini((403, {"error": {"status": "PERMISSION_DENIED"}}))
        self.verifier_degrade(self.analyser(self.demande(self.commerce, [(self.sucre, 160)])), "CLE_INVALIDE")

    def test_quota_depasse(self):
        self.gemini((429, {"error": {"status": "RESOURCE_EXHAUSTED"}}))
        self.verifier_degrade(self.analyser(self.demande(self.commerce, [(self.sucre, 160)])), "QUOTA")

    def test_gemini_indisponible(self):
        self.gemini((503, {}))
        self.verifier_degrade(self.analyser(self.demande(self.commerce, [(self.sucre, 160)])), "SERVICE")

    def test_reponse_json_invalide(self):
        self.gemini((200, {"candidates": [{"finishReason": "STOP", "content": {"parts": [{"text": "pas du JSON"}]}}]}))
        self.verifier_degrade(self.analyser(self.demande(self.commerce, [(self.sucre, 160)])), "REPONSE_INVALIDE")

    def test_reponse_json_hors_format(self):
        self.gemini({"risk_level": "CATASTROPHE", "score": "beaucoup", "summary": ""})
        self.verifier_degrade(self.analyser(self.demande(self.commerce, [(self.sucre, 160)])), "REPONSE_INVALIDE")

    # ---- confidentialité ----
    def test_aucune_donnee_personnelle_envoyee_a_gemini(self):
        self.signalement(self.commerce)
        self.stock(self.commerce, self.sucre, 150)
        faux = self.gemini(evaluation_ia())
        self.analyser(self.demande(self.commerce, [(self.sucre, 160)]))
        envoye = self.texte_envoye(faux)
        for interdit in ("Épicerie Secrète", "Secrète", "12 rue du Secret", "commercant_t", "Karim",
                         "Ben Salah", "20 123 456", "example.test", "36.8", "10.18",
                         "description libre", CLE_FACTICE, "commerce_id", "demande_id"):
            self.assertNotIn(interdit, envoye, interdit)
        # ... mais les faits utiles à l'analyse sont bien là
        for attendu in ("Sucre", "Tunis", "160", "DEPASSEMENT_PLAFOND", "<donnees>"):
            self.assertIn(attendu, envoye)
        self.assertEqual(faux.call_args.args[3], CLE_FACTICE)      # la clé n'est que dans l'en-tête


class ComportementsTests(BaseIATest):
    def suspects(self, n):
        """n demandes de 250 (score 50, MOYEN) dans n commerces différents."""
        demandes = []
        for i in range(n):
            commerce = self.nouveau_commerce(f"Suspect {i}", self.tunis, f"adresse {i}", 36.7 + i / 100, 10.3)
            demandes.append(self.demande(commerce, [(self.sucre, 250)]))
        return demandes

    def lister(self, role=Role.ADMIN, **kw):
        return services.lister_comportements(role, **kw)

    def analyser(self, role=Role.ADMIN, **kw):
        return services.analyser_comportements(self.admin, role, **kw)

    def test_liste_par_defaut_sans_les_demandes_normales(self):
        self.suspects(3)
        normale = self.demande(self.commerce, [(self.sucre, 40)])
        res = self.lister()
        self.assertEqual(res["total"], 3)
        self.assertTrue(all(l["niveau_regles"] == "MOYEN" for l in res["lignes"]))
        faibles = self.lister(niveau="FAIBLE")
        self.assertEqual([l["demande_id"] for l in faibles["lignes"]], [normale.pk])

    def test_filtres_produit_et_gouvernorat(self):
        self.suspects(2)
        self.demande(self.commerce_sfax, [(self.huile, 300)])
        self.assertEqual(self.lister(gouvernorat="Sfax")["total"], 1)
        self.assertEqual(self.lister(produit_id=self.huile.pk)["total"], 1)
        self.assertEqual(self.lister(produit_id=self.sucre.pk, gouvernorat="Sfax")["total"], 0)
        self.assertEqual(self.lister(statut=StatutDemande.LIVREE)["total"], 0)

    def test_tri_par_score_decroissant(self):
        petite = self.demande(self.commerce, [(self.sucre, 160)])       # 35
        grosse = self.demande(self.commerce_sfax, [(self.sucre, 300)])  # 50
        self.assertEqual([l["demande_id"] for l in self.lister()["lignes"]], [grosse.pk, petite.pk])

    def test_un_seul_appel_pour_toutes_les_demandes(self):
        demandes = self.suspects(3)
        faux = self.gemini({
            "analyses": [dict(evaluation_ia("ELEVE", 70), ref=f"D{i}") for i in (1, 2, 3)],
            "synthese": "Trois demandes inhabituelles.", "recommandations_globales": ["Contrôler les stocks"]})
        res = self.analyser()
        self.assertEqual(faux.call_count, 1)
        self.assertEqual((res["nb_demandes"], res["nb_analysees"]), (3, 3))
        self.assertEqual(res["synthese"], "Trois demandes inhabituelles.")
        self.assertEqual(AnalyseIA.objects.filter(type_analyse=TypeAnalyse.COMPORTEMENT).count(), 3)
        self.assertTrue(all(l["analyse"]["niveau"] == "ELEVE" for l in res["lignes"]))
        self.assertEqual({a.demande_id for a in AnalyseIA.objects.all()}, {d.pk for d in demandes})

    def test_les_references_temporaires_sont_traduites_en_libelles_neutres(self):
        demandes = self.suspects(2)
        self.gemini({
            "analyses": [dict(evaluation_ia("ELEVE", 70, summary="D1 ressemble à D10 et C1.",
                                            reasons=["Le commerce C1 a déjà été signalé, vérifier du commerce C1"],
                                            recommendations=["Contrôler C1"]), ref="D1"),
                         dict(evaluation_ia("ELEVE", 70), ref="D2")],
            "synthese": "D1 et D2 sont proches ; voir C1.", "recommandations_globales": ["Visiter C2"]})
        res = self.analyser()
        premiere = res["lignes"][0]["analyse"]
        textes = [res["synthese"], *res["recommandations_globales"], premiere["resume"],
                  *premiere["motifs"], *premiere["recommandations"]]
        for texte in textes:
            for ref in ("D1", "D2", "C1", "C2"):
                self.assertNotRegex(texte, rf"(?<![A-Za-z0-9]){ref}(?![A-Za-z0-9])")
        self.assertNotIn("commerce le commerce", " ".join(textes))
        self.assertIn("D10", premiere["resume"])          # « D10 » n'est pas « D1 »
        self.assertIn("le commerce de la demande n°", res["synthese"])
        self.assertIn("la demande n°", res["synthese"])
        self.assertNotIn("C1", str(AnalyseIA.objects.values_list("resultat", flat=True)))
        self.assertTrue({d.pk for d in demandes})

    def test_reference_inconnue_ignoree_et_element_manquant(self):
        self.suspects(3)
        self.gemini({"analyses": [dict(evaluation_ia(), ref="D1"), dict(evaluation_ia(), ref="D99"),
                                  dict(evaluation_ia(), ref="D2")]})
        res = self.analyser()
        self.assertEqual(res["nb_analysees"], 2)
        self.assertEqual(sum(1 for l in res["lignes"] if l["analyse"] is None), 1)

    def test_lot_entierement_invalide(self):
        self.suspects(2)
        self.gemini({"analyses": [{"ref": "D1", "risk_level": "?", "score": 1, "summary": "x"}]})
        res = self.analyser()
        self.assertFalse(res["ia_disponible"])
        self.assertEqual(res["erreur"]["code"], "REPONSE_INVALIDE")
        self.assertEqual(len(res["lignes"]), 2)                    # les règles répondent quand même
        self.assertEqual(AnalyseIA.objects.count(), 0)

    @override_settings(GEMINI_API_KEY="")
    def test_cle_absente_liste_toujours_disponible(self):
        self.suspects(2)
        res = self.analyser()
        self.assertEqual(res["erreur"]["code"], "CLE_ABSENTE")
        self.assertEqual(len(res["lignes"]), 2)
        self.assertEqual(self.lister()["total"], 2)

    def test_lot_limite_a_dix_demandes(self):
        self.suspects(12)
        faux = self.gemini({"analyses": [dict(evaluation_ia(), ref=f"D{i}") for i in range(1, 11)]})
        res = self.analyser()
        envoye = self.texte_envoye(faux)
        self.assertEqual(res["nb_demandes"], services.MAX_LOT_COMPORTEMENTS)
        self.assertIn('\\"ref\\": \\"D10\\"', envoye)
        self.assertNotIn("D11", envoye)

    def test_lot_modifie_est_reanalyse_en_entier_puis_remis_en_cache(self):
        """La synthèse porte sur l'ensemble affiché : si le lot change, tout le lot est renvoyé (un seul appel)."""
        self.suspects(2)
        faux = self.gemini({"analyses": [dict(evaluation_ia(), ref="D1"), dict(evaluation_ia(), ref="D2")]},
                           {"analyses": [dict(evaluation_ia(), ref=f"D{i}") for i in (1, 2, 3)],
                            "synthese": "Vue d'ensemble du lot.", "recommandations_globales": ["Vérifier."]})
        self.analyser()
        self.demande(self.commerce_sfax, [(self.sucre, 250)])          # une 3e demande suspecte, ailleurs
        res = self.analyser()
        self.assertEqual(faux.call_count, 2)
        self.assertEqual((res["nb_demandes"], res["nb_depuis_cache"], res["nb_nouvelles"]), (3, 0, 3))
        # lot identique ensuite : plus aucun appel, et la synthèse est restituée depuis le cache
        res = self.analyser()
        self.assertEqual(faux.call_count, 2)
        self.assertEqual((res["nb_depuis_cache"], res["nb_nouvelles"]), (3, 0))
        self.assertEqual(res["synthese"], "Vue d'ensemble du lot.")
        self.assertEqual(res["recommandations_globales"], ["Vérifier."])

    def test_demandes_choisies_meme_normales(self):
        normale = self.demande(self.commerce, [(self.sucre, 40)])
        self.gemini({"analyses": [dict(evaluation_ia("FAIBLE", 10), ref="D1")]})
        res = self.analyser(ids=[normale.pk])
        self.assertEqual(res["nb_analysees"], 1)

    def test_rien_a_analyser(self):
        faux = self.gemini()
        res = self.analyser()
        self.assertEqual(res["nb_demandes"], 0)
        self.assertIn("Aucune demande", res["message"])
        faux.assert_not_called()

    def test_identite_reservee_a_l_administrateur(self):
        self.suspects(1)
        admin = self.lister(Role.ADMIN)["lignes"][0]
        inspecteur = self.lister(Role.INSPECTEUR)["lignes"][0]
        self.assertEqual(admin["commercant"], "Karim Ben Salah")
        self.assertEqual(admin["commerce"]["adresse"], "adresse 0")
        self.assertIsNone(inspecteur["commercant"])
        self.assertIsNone(inspecteur["commerce"]["adresse"])
        self.assertEqual(inspecteur["commerce"]["nom"], "Suspect 0")      # le commerce reste identifiable


class PenurieServicesTests(BaseIATest):
    def risque(self):
        self.lot_central("Sucre", 100)
        self.stock(self.commerce, self.sucre, 5, seuil=10)
        self.demande(self.commerce, [(self.sucre, 300)])

    def test_analyse_enregistree_puis_marquee_perimee(self):
        self.risque()
        faux = self.gemini({"analyses": [dict(evaluation_ia("ELEVE", 80), ref="R1")],
                            "synthese": "Tunis est sous tension.", "recommandations_globales": ["Réapprovisionner"]})
        res = services.analyser_penurie(self.admin, Role.ADMIN)
        self.assertEqual(faux.call_count, 1)
        self.assertEqual((res["nb_regions"], res["nb_analysees"]), (1, 1))
        self.assertEqual(res["cellules"][0]["analyse"]["niveau"], "ELEVE")
        self.assertEqual(AnalyseIA.objects.get().gouvernorat, "Tunis")
        vue = services.evaluer_penurie(Role.ADMIN)
        self.assertTrue(vue["cellules"][0]["analyse"]["a_jour"])
        self.demande(self.commerce, [(self.sucre, 10)])                     # la demande change
        self.assertFalse(services.evaluer_penurie(Role.ADMIN)["cellules"][0]["analyse"]["a_jour"])

    def test_cache(self):
        self.risque()
        faux = self.gemini({"analyses": [dict(evaluation_ia("ELEVE", 80), ref="R1")]})
        services.analyser_penurie(self.admin, Role.ADMIN)
        res = services.analyser_penurie(self.admin, Role.ADMIN)
        self.assertEqual((faux.call_count, res["nb_depuis_cache"]), (1, 1))

    def test_aucun_risque_aucun_appel(self):
        faux = self.gemini()
        self.demande(self.commerce, [(self.sucre, 10)])
        self.lot_central("Sucre", 1000)
        self.stock(self.commerce, self.sucre, 500, seuil=10)
        res = services.analyser_penurie(self.admin, Role.ADMIN)
        self.assertIn("Aucun risque", res["message"])
        faux.assert_not_called()

    def test_gemini_indisponible_les_regles_repondent(self):
        self.risque()
        self.gemini((429, {}))
        res = services.analyser_penurie(self.admin, Role.ADMIN)
        self.assertEqual(res["erreur"]["code"], "QUOTA")
        self.assertEqual(res["cellules"][0]["niveau_regles"], "ELEVE")
        self.assertIsNone(res["cellules"][0]["analyse"])

    def test_donnees_envoyees_agregees_et_anonymes(self):
        self.risque()
        faux = self.gemini({"analyses": [dict(evaluation_ia("ELEVE", 80), ref="R1")]})
        services.analyser_penurie(self.admin, Role.ADMIN)
        envoye = self.texte_envoye(faux)
        for interdit in ("Épicerie Secrète", "12 rue du Secret", "commercant_t", "Karim", "36.8", "latitude"):
            self.assertNotIn(interdit, envoye)
        for attendu in ("Tunis", "Sucre", "COUVERTURE_CENTRALE", "limites", "national"):
            self.assertIn(attendu, envoye)

    def test_filtre_par_niveau(self):
        self.risque()
        self.demande(self.commerce_sfax, [(self.huile, 5)])
        self.assertEqual(len(services.evaluer_penurie(Role.ADMIN, niveau="ELEVE")["cellules"]), 1)
        self.assertEqual(len(services.evaluer_penurie(Role.ADMIN)["cellules"]), 2)


class HistoriqueEtSyntheseTests(BaseIATest):
    def setUp(self):
        super().setUp()
        self.demande_a = self.demande(self.commerce, [(self.sucre, 160)])
        self.demande_b = self.demande(self.commerce_sfax, [(self.huile, 200)])
        self.gemini(evaluation_ia("MOYEN", 45), {"analyses": [dict(evaluation_ia("ELEVE", 80), ref="D1")]},
                    evaluation_ia("FAIBLE", 10))
        services.analyser_demande(self.demande_a, self.admin, Role.ADMIN)
        services.analyser_comportements(self.admin, Role.ADMIN, gouvernorat="Sfax")
        self.lot_central("Sucre", 10)
        self.gemini({"analyses": [dict(evaluation_ia("ELEVE", 80), ref="R1")]})
        services.analyser_penurie(self.admin, Role.ADMIN)

    def test_l_historique_depend_du_role(self):
        types = lambda role: {a["type"] for a in services.historique(role)["analyses"]}  # noqa: E731
        self.assertEqual(types(Role.ADMIN), {"DEMANDE", "COMPORTEMENT", "PENURIE"})
        self.assertEqual(types(Role.INSPECTEUR), {"DEMANDE", "COMPORTEMENT", "PENURIE"})
        self.assertEqual(types(Role.GROSSISTE), {"DEMANDE", "PENURIE"})
        self.assertEqual(types(Role.LOGISTICIEN), {"PENURIE"})
        self.assertEqual(services.historique(Role.COMMERCANT)["total"], 0)

    def test_filtres_de_l_historique(self):
        h = lambda **kw: services.historique(Role.ADMIN, **kw)  # noqa: E731
        self.assertEqual(h(gouvernorat="Sfax")["total"], 1)
        self.assertEqual(h(type_analyse="PENURIE")["total"], 1)
        self.assertEqual(h(produit_id=self.huile.pk)["total"], 1)
        self.assertEqual(h(niveau="ELEVE")["total"], 2)
        self.assertEqual(h(niveau="FAIBLE")["total"], 0)
        self.assertEqual(h(limite=1)["analyses"].__len__(), 1)

    def test_historique_sans_donnee_personnelle(self):
        brut = str(services.historique(Role.ADMIN))
        for interdit in ("Épicerie Secrète", "12 rue du Secret", "Karim", "commercant_t"):
            self.assertNotIn(interdit, brut)

    def test_synthese(self):
        s = services.synthese(Role.ADMIN)
        self.assertEqual(s["demandes_en_attente"], 2)
        self.assertEqual(s["demandes_a_risque"], 2)
        self.assertEqual(sum(s["repartition_regles"].values()), 2)
        self.assertEqual(s["analyses_total"], 3)
        self.assertEqual(s["analyses_par_type"], {"DEMANDE": 1, "COMPORTEMENT": 1, "PENURIE": 1})
        self.assertEqual(s["demandes_analysees_ia"], 2)
        self.assertIsNotNone(s["derniere_analyse"])
        self.assertTrue(s["ia"]["configuree"])
        self.assertNotIn(CLE_FACTICE, str(s))
        self.assertEqual(services.synthese(Role.ADMIN, gouvernorat="Sfax")["demandes_en_attente"], 1)
        self.assertEqual(services.synthese(Role.GROSSISTE)["analyses_par_type"], {"DEMANDE": 1, "PENURIE": 1})

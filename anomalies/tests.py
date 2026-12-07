from django.contrib.auth import get_user_model
from django.test import TestCase
from rest_framework.test import APIClient

from comptes.models import Profil, Role
from demandes.models import Commerce, ZoneGeographique

from .models import Alerte, Inspecteur, SignalementAnomalie, TypeAnomalie, Urgence
from .services import calculer_urgence, signalements_lies


class AnomaliesTestCase(TestCase):
    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.admin = User.objects.create_superuser("admin", password="x")
        cls.zone_a = ZoneGeographique.objects.create(nom="Zone A", gouvernorat="Tunis")
        cls.zone_b = ZoneGeographique.objects.create(nom="Zone B", gouvernorat="Sfax")
        cls.c1 = Commerce.objects.create(commercant=cls.admin, nom_boutique="C1", zone=cls.zone_a)
        cls.c2 = Commerce.objects.create(commercant=cls.admin, nom_boutique="C2", zone=cls.zone_a)
        cls.c3 = Commerce.objects.create(commercant=cls.admin, nom_boutique="C3", zone=cls.zone_b)

    def setUp(self):
        self.client.force_login(self.admin)  # l'API des signalements exige maintenant d'être connecté

    def poster(self, commerce, type_anomalie=TypeAnomalie.PRIX_ABUSIF, description="Test"):
        return self.client.post("/api/signalements/", {
            "commerce": commerce.pk if commerce else None,
            "type_anomalie": type_anomalie, "description": description,
        }, content_type="application/json")

    def test_creation_genere_alerte_et_regroupe_par_zone(self):
        r1 = self.poster(self.c1)
        self.assertEqual(r1.status_code, 201)
        self.assertEqual(Alerte.objects.count(), 1)
        self.assertEqual(Alerte.objects.get().niveau_urgence, Urgence.FAIBLE)

        self.poster(self.c2)                       # même zone -> même alerte
        self.assertEqual(Alerte.objects.count(), 1)
        self.assertEqual(Alerte.objects.get().niveau_urgence, Urgence.MOYENNE)

        self.poster(self.c3)                       # autre zone -> nouvelle alerte
        self.assertEqual(Alerte.objects.count(), 2)

    def test_escalade_jusqu_a_critique(self):
        for _ in range(5):
            self.poster(self.c1)
        self.assertEqual(Alerte.objects.get().niveau_urgence, Urgence.CRITIQUE)

    def test_produit_perime_force_au_moins_elevee(self):
        self.poster(self.c1, TypeAnomalie.PRODUIT_PERIME)
        self.assertEqual(Alerte.objects.get().niveau_urgence, Urgence.ELEVEE)

    def test_signalement_sans_commerce_ne_cree_pas_d_alerte(self):
        r = self.poster(None, TypeAnomalie.AUTRE)
        self.assertEqual(r.status_code, 201)
        self.assertEqual(Alerte.objects.count(), 0)

    def test_description_obligatoire(self):
        self.assertEqual(self.poster(self.c1, description="   ").status_code, 400)

    def test_alertes_triees_par_urgence(self):
        self.poster(self.c3)                                          # FAIBLE (zone B)
        self.poster(self.c1, TypeAnomalie.PRODUIT_PERIME)             # ELEVEE (zone A)
        data = self.client.get("/api/alertes/").json()
        self.assertEqual([a["niveau_urgence"] for a in data], ["ELEVEE", "FAIBLE"])
        self.assertEqual(self.client.get("/api/alertes/?urgence=FAIBLE").json()[0]["zone_nom"], "Zone B")
        self.assertEqual(self.client.get("/api/alertes/resume/").json(),
                         {"FAIBLE": 1, "MOYENNE": 0, "ELEVEE": 1, "CRITIQUE": 0})

    def test_anomalies_liees(self):
        self.poster(self.c1)
        self.poster(self.c2)    # même alerte que le 1er
        self.poster(self.c3)    # autre zone, sans lien
        premier = SignalementAnomalie.objects.order_by("pk").first()
        self.assertEqual(signalements_lies(premier).count(), 1)
        data = self.client.get(f"/api/signalements/{premier.pk}/liees/").json()
        self.assertEqual(len(data), 1)

    def test_liste_filtrable_par_type(self):
        self.poster(self.c1, TypeAnomalie.PRIX_ABUSIF)
        self.poster(self.c1, TypeAnomalie.AUTRE)
        data = self.client.get("/api/signalements/?type=AUTRE").json()
        self.assertEqual(len(data), 1)

    def test_calculer_urgence_seuils(self):
        mk = lambda n: [SignalementAnomalie(type_anomalie=TypeAnomalie.AUTRE) for _ in range(n)]
        self.assertEqual([calculer_urgence(mk(n)) for n in (1, 2, 3, 4, 5, 9)],
                         ["FAIBLE", "MOYENNE", "ELEVEE", "ELEVEE", "CRITIQUE", "CRITIQUE"])

    def test_badge_deja_pris_ne_bloque_pas_la_creation(self):
        """Régression : le badge auto de l'inspecteur par défaut ne doit jamais entrer en collision."""
        autre = get_user_model().objects.create_user("autre")
        Inspecteur.objects.create(user=autre, badge_inspecteur=f"INSP-{self.admin.pk:04d}")
        self.assertEqual(self.poster(self.c1).status_code, 201)
        self.assertEqual(Inspecteur.objects.filter(user=self.admin).count(), 1)


class ModificationSuppressionTests(AnomaliesTestCase):
    """Modifier / supprimer un signalement garde les alertes cohérentes ; droits par rôle."""

    def creer(self, commerce, type_anomalie=TypeAnomalie.PRIX_ABUSIF):
        return self.poster(commerce, type_anomalie).json()["id"]

    def modifier(self, pk, **data):
        return self.client.patch(f"/api/signalements/{pk}/", data, content_type="application/json")

    def test_modifier_description_garde_les_alertes(self):
        pk = self.creer(self.c1)
        alerte = Alerte.objects.get()
        r = self.modifier(pk, description="Nouvelle description")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(SignalementAnomalie.objects.get(pk=pk).description, "Nouvelle description")
        self.assertEqual(list(SignalementAnomalie.objects.get(pk=pk).alertes.all()), [alerte])

    def test_changer_le_type_recalcule_l_urgence(self):
        pk = self.creer(self.c1)
        self.assertEqual(Alerte.objects.get().niveau_urgence, Urgence.FAIBLE)
        self.modifier(pk, type_anomalie=TypeAnomalie.PRODUIT_PERIME)
        self.assertEqual(Alerte.objects.get().niveau_urgence, Urgence.ELEVEE)   # produit périmé => au moins ELEVEE
        self.modifier(pk, type_anomalie=TypeAnomalie.AUTRE)
        self.assertEqual(Alerte.objects.get().niveau_urgence, Urgence.FAIBLE)

    def test_changer_de_commerce_et_de_zone_deplace_le_signalement(self):
        pk = self.creer(self.c1)                              # zone A
        pk2 = self.creer(self.c2)                             # zone A, même alerte -> MOYENNE
        self.assertEqual(Alerte.objects.get().niveau_urgence, Urgence.MOYENNE)
        self.modifier(pk, commerce=self.c3.pk)                # zone B
        zones = {a.zone_id: a for a in Alerte.objects.all()}
        self.assertEqual(set(zones), {self.zone_a.pk, self.zone_b.pk})
        self.assertEqual(zones[self.zone_a.pk].niveau_urgence, Urgence.FAIBLE)  # A n'a plus que pk2
        self.assertEqual(zones[self.zone_a.pk].signalements.get().pk, pk2)
        self.assertEqual(zones[self.zone_b.pk].signalements.get().pk, pk)

    def test_retirer_le_commerce_supprime_l_alerte_devenue_vide(self):
        pk = self.creer(self.c1)
        self.assertEqual(self.modifier(pk, commerce=None).status_code, 200)
        self.assertEqual(Alerte.objects.count(), 0)

    def test_supprimer_met_a_jour_ou_supprime_l_alerte(self):
        a, b = self.creer(self.c1), self.creer(self.c2)       # même alerte, MOYENNE
        self.assertEqual(self.client.delete(f"/api/signalements/{a}/").status_code, 204)
        self.assertEqual(Alerte.objects.get().niveau_urgence, Urgence.FAIBLE)
        self.assertEqual(self.client.delete(f"/api/signalements/{b}/").status_code, 204)
        self.assertEqual(Alerte.objects.count(), 0)
        self.assertEqual(SignalementAnomalie.objects.count(), 0)

    def test_description_vide_refusee_a_la_modification(self):
        pk = self.creer(self.c1)
        self.assertEqual(self.modifier(pk, description="  ").status_code, 400)

    def test_acces_anonyme_refuse(self):
        pk = self.creer(self.c1)
        self.client.logout()
        self.assertEqual(self.client.get("/api/signalements/").status_code, 401)
        self.assertEqual(self.modifier(pk, description="x").status_code, 401)
        self.assertEqual(self.client.delete(f"/api/signalements/{pk}/").status_code, 401)

    def test_droits_par_role(self):
        from comptes.models import Profil, Role
        User = get_user_model()
        pk = self.creer(self.c1)                              # auteur : admin
        insp = User.objects.create_user("insp", password="x")
        Profil.objects.filter(user=insp).update(role=Role.INSPECTEUR)
        insp = User.objects.get(pk=insp.pk)
        autre = User.objects.create_user("autre_insp", password="x")
        Profil.objects.filter(user=autre).update(role=Role.INSPECTEUR)
        autre = User.objects.get(pk=autre.pk)
        marchand = User.objects.create_user("marchand", password="x")

        # un commerçant ne peut voir que les signalements de ses commerces
        self.client.force_login(marchand)
        self.assertEqual(self.client.get("/api/signalements/").status_code, 200)
        self.assertEqual(self.client.get(f"/api/signalements/{pk}/").status_code, 404)
        self.assertEqual(self.modifier(pk, description="x").status_code, 404)
        self.assertEqual(self.client.delete(f"/api/signalements/{pk}/").status_code, 404)

        # un inspecteur : seulement SES signalements
        self.client.force_login(insp)
        mien = self.creer(self.c2)
        self.assertTrue(self.client.get(f"/api/signalements/{mien}/").json()["peut_modifier"])
        self.assertEqual(self.modifier(mien, description="modifié par son auteur").status_code, 200)
        self.assertEqual(self.modifier(pk, description="x").status_code, 403)       # celui de l'admin
        self.client.force_login(autre)
        self.assertEqual(self.modifier(mien, description="x").status_code, 403)     # celui d'un collègue
        self.assertEqual(self.client.delete(f"/api/signalements/{mien}/").status_code, 403)

        # l'administrateur peut tout
        self.client.force_login(self.admin)
        self.assertEqual(self.client.delete(f"/api/signalements/{mien}/").status_code, 204)

    def test_auteur_est_le_compte_connecte(self):
        from comptes.models import Profil, Role
        insp = get_user_model().objects.create_user("insp2", password="x")
        Profil.objects.filter(user=insp).update(role=Role.INSPECTEUR)
        self.client.force_login(insp)
        pk = self.creer(self.c1)
        self.assertEqual(SignalementAnomalie.objects.get(pk=pk).inspecteur.user, insp)


class StatistiquesTests(AnomaliesTestCase):
    def stats(self):
        return self.client.get("/api/signalements/stats/").json()

    def test_acces_anonyme_refuse(self):
        self.client.logout()
        self.assertEqual(self.client.get("/api/signalements/stats/").status_code, 401)

    def test_base_vide(self):
        d = self.stats()
        self.assertEqual((d["total"], d["sans_commerce"], d["zones_touchees"]), (0, 0, 0))
        self.assertEqual(d["par_zone"], [])
        self.assertEqual(len(d["evolution"]), 14)
        self.assertEqual(sum(t["n"] for t in d["par_type"]), 0)

    def test_comptages(self):
        self.poster(self.c1, TypeAnomalie.PRIX_ABUSIF)
        self.poster(self.c1, TypeAnomalie.PRIX_ABUSIF)
        self.poster(self.c2, TypeAnomalie.PRODUIT_PERIME)     # zone A
        self.poster(self.c3, TypeAnomalie.AUTRE)              # zone B
        self.poster(None, TypeAnomalie.AUTRE)                 # sans commerce
        d = self.stats()
        self.assertEqual(d["total"], 5)
        self.assertEqual(d["sept_jours"], 5)
        self.assertEqual(d["sans_commerce"], 1)
        self.assertEqual(d["zones_touchees"], 2)
        types = {t["code"]: t["n"] for t in d["par_type"]}
        self.assertEqual(types, {"PRIX_ABUSIF": 2, "STOCKAGE_EXCESSIF": 0, "PRODUIT_PERIME": 1, "AUTRE": 2})
        self.assertEqual(d["par_zone"][0], {"zone": "Zone A", "gouvernorat": "Tunis", "n": 3})
        self.assertEqual(d["par_gouvernorat"][1], {"gouvernorat": "Sfax", "n": 1})
        self.assertEqual(d["top_commerces"][0], {"commerce": "C1", "zone": "Zone A", "n": 2})
        self.assertEqual(sum(j["n"] for j in d["evolution"]), 5)

    def test_suivi_des_suppressions(self):
        pk = self.poster(self.c1).json()["id"]
        self.client.delete(f"/api/signalements/{pk}/")
        self.assertEqual(self.stats()["total"], 0)


# ======================================================================
# Suivi du traitement, photos de preuve, commentaires, filtres / tri / pages
# ======================================================================
import io
import shutil
import tempfile
from datetime import timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from django.utils import timezone
from PIL import Image

from comptes.models import Profil, Role

from .models import CommentaireSignalement, HistoriqueStatut, PhotoSignalement, StatutSignalement

MEDIA_TEST = tempfile.mkdtemp(prefix="tunisupply_media_")


def faux_png(nom="preuve.png", taille=(8, 8)):
    buf = io.BytesIO()
    Image.new("RGB", taille, "red").save(buf, "PNG")
    return SimpleUploadedFile(nom, buf.getvalue(), content_type="image/png")


class SuiviTestCase(TestCase):
    """Jeu de données commun aux tests ci-dessous (ne dérive pas d'AnomaliesTestCase pour ne pas
    rejouer ses tests)."""

    @classmethod
    def setUpTestData(cls):
        User = get_user_model()
        cls.admin = User.objects.create_superuser("admin", password="x")
        cls.zone_a = ZoneGeographique.objects.create(nom="Zone A", gouvernorat="Tunis")
        cls.zone_b = ZoneGeographique.objects.create(nom="Zone B", gouvernorat="Sfax")
        cls.c1 = Commerce.objects.create(commercant=cls.admin, nom_boutique="C1", zone=cls.zone_a)
        cls.c2 = Commerce.objects.create(commercant=cls.admin, nom_boutique="C2", zone=cls.zone_a)
        cls.c3 = Commerce.objects.create(commercant=cls.admin, nom_boutique="C3", zone=cls.zone_b)

    def setUp(self):
        self.client.force_login(self.admin)

    def poster(self, commerce, type_anomalie=TypeAnomalie.PRIX_ABUSIF, description="Test"):
        return self.client.post("/api/signalements/", {
            "commerce": commerce.pk if commerce else None,
            "type_anomalie": type_anomalie, "description": description,
        }, content_type="application/json")

    def creer(self, commerce=None, type_anomalie=TypeAnomalie.PRIX_ABUSIF, description="Test"):
        return self.poster(commerce or self.c1, type_anomalie, description).json()["id"]

    def utilisateur(self, nom, role):
        u = get_user_model().objects.create_user(nom, password="x")
        Profil.objects.filter(user=u).update(role=role)
        return get_user_model().objects.get(pk=u.pk)


class StatutTests(SuiviTestCase):
    def changer(self, pk, statut, note=""):
        return self.client.post(f"/api/signalements/{pk}/statut/", {"statut": statut, "note": note},
                                content_type="application/json")

    def test_nouveau_par_defaut_avec_historique_initial(self):
        pk = self.creer()
        d = self.client.get(f"/api/signalements/{pk}/").json()
        self.assertEqual(d["statut"], "NOUVEAU")
        self.assertEqual([h["nouveau_statut"] for h in d["historique"]], ["NOUVEAU"])
        self.assertIsNone(d["historique"][0]["ancien_label"])

    def test_cycle_de_traitement_et_historique(self):
        pk = self.creer()
        self.assertEqual(self.changer(pk, "EN_COURS", "Inspection prévue lundi").status_code, 200)
        r = self.changer(pk, "RESOLU", "Prix corrigé")
        self.assertEqual(r.json()["statut"], "RESOLU")
        histo = r.json()["historique"]
        self.assertEqual([(h["ancien_statut"], h["nouveau_statut"]) for h in histo],
                         [("", "NOUVEAU"), ("NOUVEAU", "EN_COURS"), ("EN_COURS", "RESOLU")])
        self.assertEqual(histo[1]["note"], "Inspection prévue lundi")
        self.assertEqual(histo[2]["auteur_nom"], "admin")

    def test_meme_statut_n_ajoute_pas_de_ligne(self):
        pk = self.creer()
        self.changer(pk, "NOUVEAU")
        self.assertEqual(HistoriqueStatut.objects.filter(signalement_id=pk).count(), 1)

    def test_rejet_exige_un_motif(self):
        pk = self.creer()
        self.assertEqual(self.changer(pk, "REJETE").status_code, 400)
        self.assertEqual(self.changer(pk, "REJETE", "Doublon du #1").status_code, 200)

    def test_statut_invalide(self):
        self.assertEqual(self.changer(self.creer(), "N_IMPORTE_QUOI").status_code, 400)

    def test_statut_non_modifiable_par_patch(self):
        pk = self.creer()
        self.client.patch(f"/api/signalements/{pk}/", {"statut": "RESOLU"}, content_type="application/json")
        self.assertEqual(SignalementAnomalie.objects.get(pk=pk).statut, "NOUVEAU")

    def test_droits_de_traitement(self):
        pk = self.creer()
        self.client.force_login(self.utilisateur("marchand", Role.COMMERCANT))
        self.assertEqual(self.changer(pk, "EN_COURS").status_code, 403)
        self.assertEqual(self.client.get(f"/api/signalements/{pk}/").status_code, 404)
        # tout inspecteur peut traiter, même un signalement qu'il n'a pas écrit
        self.client.force_login(self.utilisateur("insp", Role.INSPECTEUR))
        self.assertEqual(self.changer(pk, "EN_COURS").status_code, 200)

    def test_anonyme_refuse(self):
        pk = self.creer()
        self.client.logout()
        self.assertEqual(self.changer(pk, "EN_COURS").status_code, 401)


@override_settings(MEDIA_ROOT=MEDIA_TEST)
class PhotoTests(SuiviTestCase):
    @classmethod
    def tearDownClass(cls):
        super().tearDownClass()
        shutil.rmtree(MEDIA_TEST, ignore_errors=True)

    def envoyer(self, pk, *fichiers):
        return self.client.post(f"/api/signalements/{pk}/photos/", {"images": list(fichiers)})

    def test_ajout_et_affichage(self):
        pk = self.creer()
        r = self.envoyer(pk, faux_png("a.png"), faux_png("b.png"))
        self.assertEqual(r.status_code, 201)
        self.assertEqual(len(r.json()), 2)
        d = self.client.get(f"/api/signalements/{pk}/").json()
        self.assertEqual(len(d["photos"]), 2)
        self.assertTrue(d["photos"][0]["url"].startswith("/media/signalements/"))
        self.assertEqual(d["nb_photos"], 2)

    def test_limite_de_5_photos(self):
        pk = self.creer()
        self.assertEqual(self.envoyer(pk, *[faux_png(f"{i}.png") for i in range(5)]).status_code, 201)
        self.assertEqual(self.envoyer(pk, faux_png("6.png")).status_code, 400)

    def test_fichier_non_image_refuse(self):
        pk = self.creer()
        faux = SimpleUploadedFile("virus.png", b"pas une image", content_type="image/png")
        self.assertEqual(self.envoyer(pk, faux).status_code, 400)
        self.assertEqual(PhotoSignalement.objects.count(), 0)

    def test_aucun_fichier(self):
        self.assertEqual(self.envoyer(self.creer()).status_code, 400)

    def test_seuls_auteur_et_admin(self):
        pk = self.creer()                                       # auteur : admin
        self.client.force_login(self.utilisateur("insp", Role.INSPECTEUR))
        self.assertEqual(self.envoyer(pk, faux_png()).status_code, 403)
        self.client.force_login(self.admin)
        pid = self.envoyer(pk, faux_png()).json()[0]["id"]
        self.client.force_login(self.utilisateur("insp2", Role.INSPECTEUR))
        self.assertEqual(self.client.delete(f"/api/signalements/{pk}/photos/{pid}/").status_code, 403)

    def test_suppression_efface_le_fichier(self):
        import os
        pk = self.creer()
        pid = self.envoyer(pk, faux_png()).json()[0]["id"]
        chemin = PhotoSignalement.objects.get(pk=pid).image.path
        self.assertTrue(os.path.exists(chemin))
        self.assertEqual(self.client.delete(f"/api/signalements/{pk}/photos/{pid}/").status_code, 204)
        self.assertFalse(os.path.exists(chemin))

    def test_supprimer_le_signalement_efface_les_photos(self):
        import os
        pk = self.creer()
        self.envoyer(pk, faux_png())
        chemin = PhotoSignalement.objects.get().image.path
        self.client.delete(f"/api/signalements/{pk}/")
        self.assertFalse(os.path.exists(chemin))


class CommentaireTests(SuiviTestCase):
    def commenter(self, pk, texte="Vu sur place"):
        return self.client.post(f"/api/signalements/{pk}/commentaires/", {"texte": texte},
                                content_type="application/json")

    def test_tout_compte_connecte_peut_commenter(self):
        marchand = self.utilisateur("marchand", Role.COMMERCANT)
        commerce = Commerce.objects.create(
            commercant=marchand,
            nom_boutique="Merchant comment shop",
            zone=self.zone_a,
        )
        pk = self.creer(commerce)
        self.client.force_login(marchand)
        r = self.commenter(pk)
        self.assertEqual(r.status_code, 201)
        self.assertEqual(r.json()["auteur_nom"], "marchand")
        d = self.client.get(f"/api/signalements/{pk}/").json()
        self.assertEqual(d["nb_commentaires"], 1)
        self.assertEqual(len(d["commentaires"]), 1)

    def test_commentaire_vide_refuse(self):
        self.assertEqual(self.commenter(self.creer(), "   ").status_code, 400)

    def test_suppression_auteur_ou_admin(self):
        marchand = self.utilisateur("marchand", Role.COMMERCANT)
        commerce = Commerce.objects.create(
            commercant=marchand,
            nom_boutique="Merchant comment owner shop",
            zone=self.zone_a,
        )
        pk = self.creer(commerce)
        autre = self.utilisateur("autre", Role.COMMERCANT)
        self.client.force_login(marchand)
        cid = self.commenter(pk).json()["id"]
        self.client.force_login(autre)
        self.assertEqual(self.client.delete(f"/api/signalements/{pk}/commentaires/{cid}/").status_code, 404)
        self.client.force_login(marchand)
        self.assertEqual(self.client.delete(f"/api/signalements/{pk}/commentaires/{cid}/").status_code, 204)
        cid2 = self.commenter(pk).json()["id"]
        self.client.force_login(self.admin)
        self.assertEqual(self.client.delete(f"/api/signalements/{pk}/commentaires/{cid2}/").status_code, 204)
        self.assertEqual(CommentaireSignalement.objects.count(), 0)

    def test_anonyme_refuse(self):
        pk = self.creer()
        self.client.logout()
        self.assertEqual(self.commenter(pk).status_code, 401)


class RechercheFiltresTriPagesTests(SuiviTestCase):
    def setUp(self):
        super().setUp()
        self.p1 = self.creer(self.c1, TypeAnomalie.PRIX_ABUSIF, "Huile trop chère")
        self.p2 = self.creer(self.c2, TypeAnomalie.PRODUIT_PERIME, "Semoule périmée")
        self.p3 = self.creer(self.c3, TypeAnomalie.STOCKAGE_EXCESSIF, "Sucre entassé")
        self.client.post(f"/api/signalements/{self.p2}/statut/", {"statut": "EN_COURS"},
                         content_type="application/json")

    def ids(self, query=""):
        data = self.client.get(f"/api/signalements/?{query}").json()
        data = data["results"] if isinstance(data, dict) else data
        return [s["id"] for s in data]

    def test_sans_page_la_liste_reste_un_tableau(self):
        self.assertIsInstance(self.client.get("/api/signalements/").json(), list)

    def test_recherche_texte(self):
        self.assertEqual(self.ids("q=semoule"), [self.p2])             # description
        self.assertEqual(self.ids("q=C3"), [self.p3])                  # nom du commerce
        self.assertEqual(self.ids("q=sfax"), [self.p3])                # gouvernorat
        self.assertEqual(self.ids("q=Zone A"), [self.p2, self.p1])     # zone
        self.assertEqual(self.ids("q=introuvable"), [])

    def test_filtres(self):
        self.assertEqual(self.ids(f"zone={self.zone_b.pk}"), [self.p3])
        self.assertEqual(self.ids("gouvernorat=Tunis"), [self.p2, self.p1])
        self.assertEqual(self.ids("statut=EN_COURS"), [self.p2])
        self.assertEqual(self.ids("statut=NOUVEAU&gouvernorat=Tunis"), [self.p1])
        self.assertEqual(self.ids("type=PRODUIT_PERIME"), [self.p2])

    def test_filtre_dates(self):
        aujourdhui = timezone.localdate()
        demain, hier = aujourdhui + timedelta(days=1), aujourdhui - timedelta(days=1)
        self.assertEqual(len(self.ids(f"date_min={aujourdhui}&date_max={aujourdhui}")), 3)   # bornes incluses
        self.assertEqual(self.ids(f"date_min={demain}"), [])
        self.assertEqual(self.ids(f"date_max={hier}"), [])
        SignalementAnomalie.objects.filter(pk=self.p1).update(
            date_signalement=timezone.now() - timedelta(days=30))
        self.assertEqual(self.ids(f"date_max={hier}"), [self.p1])

    def test_tri(self):
        self.assertEqual(self.ids(), [self.p3, self.p2, self.p1])                   # défaut : récents d'abord
        self.assertEqual(self.ids("tri=date"), [self.p1, self.p2, self.p3])
        self.assertEqual(self.ids("tri=commerce"), [self.p1, self.p2, self.p3])     # C1 < C2 < C3
        self.assertEqual(self.ids("tri=-commerce"), [self.p3, self.p2, self.p1])
        self.assertEqual(self.ids("tri=n_importe_quoi"), [self.p3, self.p2, self.p1])  # tri inconnu ignoré

    def test_pagination(self):
        for _ in range(9):
            self.creer()                                                    # 12 signalements au total
        d = self.client.get("/api/signalements/?page=1&taille=5").json()
        self.assertEqual((d["count"], d["page"], d["pages"], len(d["results"])), (12, 1, 3, 5))
        d3 = self.client.get("/api/signalements/?page=3&taille=5").json()
        self.assertEqual(len(d3["results"]), 2)
        self.assertEqual(self.client.get("/api/signalements/?page=9&taille=5").status_code, 404)
        # filtres + pages ensemble
        d = self.client.get("/api/signalements/?page=1&taille=5&statut=EN_COURS").json()
        self.assertEqual(d["count"], 1)

    def test_valeurs_des_filtres(self):
        d = self.client.get("/api/signalements/filtres/").json()
        self.assertEqual(d["gouvernorats"], ["Sfax", "Tunis"])
        self.assertEqual({z["nom"] for z in d["zones"]}, {"Zone A", "Zone B"})

    def test_compteurs_dans_la_liste(self):
        self.client.post(f"/api/signalements/{self.p1}/commentaires/", {"texte": "ok"},
                         content_type="application/json")
        ligne = next(s for s in self.client.get("/api/signalements/").json() if s["id"] == self.p1)
        self.assertEqual((ligne["nb_commentaires"], ligne["nb_photos"]), (1, 0))


# ======================================================================
# Anomalies liées : score, groupes, actions de groupe
# ======================================================================
from .services import analyser_liens, force_du_lien, similarite

LONGUE = "Huile subventionnée vendue 4,200 DT le litre au lieu du prix légal affiché"


class LiensTests(SuiviTestCase):
    def analyse(self, pk):
        return self.client.get(f"/api/signalements/{pk}/analyse/").json()

    def codes(self, ligne):
        return {m["code"] for m in ligne["motifs"]}

    def test_motifs_et_score(self):
        a = self.creer(self.c1)
        b = self.creer(self.c1)            # même commerce, même alerte, même type, même période
        d = self.analyse(a)
        self.assertEqual(len(d["liees"]), 1)
        ligne = d["liees"][0]
        self.assertEqual(self.codes(ligne), {"alerte", "commerce", "zone", "type", "periode", "inspecteur"})
        self.assertEqual(ligne["score"], 4 + 3 + 2 + 1 + 1 + 1)
        self.assertEqual(ligne["force"], "FORTE")

    def test_meme_zone_seulement_est_lie_mais_faible(self):
        a = self.creer(self.c1, TypeAnomalie.PRIX_ABUSIF)
        SignalementAnomalie.objects.filter(pk=a).update(inspecteur=None)
        b = self.creer(self.c2, TypeAnomalie.AUTRE)
        SignalementAnomalie.objects.filter(pk=b).update(inspecteur=None,
                                                         date_signalement=timezone.now() - timedelta(days=60))
        Alerte.objects.all().delete()                  # pas d'alerte commune : il ne reste que « même zone »
        ligne = self.analyse(a)["liees"][0]
        self.assertEqual(self.codes(ligne), {"zone"})
        self.assertEqual(ligne["force"], "FAIBLE")

    def test_type_et_periode_seuls_ne_lient_pas(self):
        a = self.creer(self.c1)
        self.creer(self.c3)                            # autre zone, autre commerce, même type, même jour
        self.assertEqual(self.analyse(a)["liees"], [])

    def test_doublon_par_description_similaire(self):
        a = self.creer(self.c1, description=LONGUE)
        b = self.creer(self.c3, description=LONGUE + " !")     # autre zone mais description quasi identique
        ligne = self.analyse(a)["liees"][0]
        self.assertEqual(ligne["id"], b)
        self.assertIn("doublon", self.codes(ligne))

    def test_similarite_ignore_les_textes_courts(self):
        self.assertEqual(similarite("Test", "Test"), 0.0)
        self.assertGreater(similarite(LONGUE, LONGUE), 0.99)
        self.assertEqual([force_du_lien(n) for n in (1, 3, 5, 6, 12)],
                         ["FAIBLE", "MOYENNE", "MOYENNE", "FORTE", "FORTE"])

    def test_tri_par_force_puis_resume(self):
        a = self.creer(self.c1)
        faible = self.creer(self.c2, TypeAnomalie.AUTRE)       # même zone/alerte
        fort = self.creer(self.c1)                             # même commerce
        d = self.analyse(a)
        self.assertEqual([x["id"] for x in d["liees"]][0], fort)
        r = d["resume"]
        self.assertEqual((r["nb_liees"], r["nb_commerces"], r["nb_zones"]), (2, 2, 1))
        self.assertEqual(r["urgence"], "ELEVEE")                # 3 signalements dans l'alerte
        self.assertEqual(r["statuts"]["NOUVEAU"], 3)
        self.assertEqual(r["nb_ouverts"], 3)
        self.assertTrue(faible)

    def test_analyse_inexistante_et_anonyme(self):
        self.assertEqual(self.client.get("/api/signalements/9999/analyse/").status_code, 404)
        self.client.logout()
        self.assertEqual(self.client.get("/api/signalements/1/analyse/").status_code, 401)


class GroupesTests(SuiviTestCase):
    def groupes(self):
        return self.client.get("/api/signalements/groupes/").json()

    def test_alertes_de_zone(self):
        self.creer(self.c1); self.creer(self.c2)               # zone A : 2 signalements
        self.creer(self.c3)                                    # zone B : 1 seul -> pas un groupe
        g = self.groupes()
        self.assertEqual(len(g["alertes"]), 1)
        self.assertEqual(g["alertes"][0]["nb"], 2)
        self.assertEqual(g["alertes"][0]["urgence"], "MOYENNE")
        self.assertTrue(g["peut_traiter"])
        ids = self.client.get(f"/api/signalements/?alerte={g['alertes'][0]['alerte']}").json()
        self.assertEqual(len(ids), 2)

    def test_recidivistes(self):
        for _ in range(2):
            self.creer(self.c1)
        self.assertEqual(self.groupes()["recidivistes"], [])
        self.creer(self.c1)
        r = self.groupes()["recidivistes"]
        self.assertEqual((len(r), r[0]["nb"], r[0]["titre"]), (1, 3, "C1"))

    def test_doublons_probables(self):
        a = self.creer(self.c1, description=LONGUE)
        b = self.creer(self.c1, description=LONGUE + " !")            # même commerce : doublon
        self.creer(self.c3, description=LONGUE)                       # même texte mais autre commerce : pas un doublon
        self.creer(self.c2, description="Autre chose de complètement différent ici et là")
        d = self.groupes()["doublons"]
        self.assertEqual(len(d), 1)
        self.assertEqual((d[0]["original"]["id"], d[0]["doublon"]["id"]), (a, b))

    def test_statut_de_groupe(self):
        a, b = self.creer(self.c1), self.creer(self.c2)
        url = "/api/signalements/statut-groupe/"
        r = self.client.post(url, {"ids": [a, b], "statut": "EN_COURS", "note": "Tournée lundi"},
                             content_type="application/json")
        self.assertEqual(r.json(), {"modifies": 2})
        self.assertEqual(HistoriqueStatut.objects.filter(nouveau_statut="EN_COURS").count(), 2)
        r = self.client.post(url, {"ids": [a, b], "statut": "EN_COURS"}, content_type="application/json")
        self.assertEqual(r.json(), {"modifies": 0})            # déjà dans ce statut
        self.assertEqual(self.client.post(url, {"ids": [a], "statut": "REJETE"},
                                          content_type="application/json").status_code, 400)  # motif requis
        self.assertEqual(self.client.post(url, {"ids": [], "statut": "RESOLU"},
                                          content_type="application/json").status_code, 400)

    def test_marquer_doublon(self):
        a, b = self.creer(self.c1), self.creer(self.c2)
        url = f"/api/signalements/{b}/doublon/"
        self.assertEqual(self.client.post(url, {"de": b}, content_type="application/json").status_code, 400)
        self.assertEqual(self.client.post(url, {"de": 9999}, content_type="application/json").status_code, 400)
        self.assertEqual(self.client.post(url, {"de": a}, content_type="application/json").status_code, 200)
        d = self.client.get(f"/api/signalements/{b}/").json()
        self.assertEqual(d["statut"], "REJETE")
        self.assertEqual(d["historique"][-1]["note"], f"Doublon du #{a}")

    def test_droits(self):
        a = self.creer(self.c1)
        self.client.force_login(self.utilisateur("marchand", Role.COMMERCANT))
        self.assertEqual(self.client.get("/api/signalements/groupes/").status_code, 403)
        for url, data in (("/api/signalements/statut-groupe/", {"ids": [a], "statut": "RESOLU"}),
                          (f"/api/signalements/{a}/doublon/", {"de": a})):
            self.assertEqual(self.client.post(url, data, content_type="application/json").status_code, 403)
        self.client.logout()
        self.assertEqual(self.client.get("/api/signalements/groupes/").status_code, 401)


class SeedRicheTests(TestCase):
    @override_settings(MEDIA_ROOT=MEDIA_TEST)
    def test_jeu_de_donnees_riche(self):
        from django.core.management import call_command
        get_user_model().objects.create_superuser("admin", password="x")
        call_command("seed_anomalies_riche", nombre=30, stdout=io.StringIO())
        self.assertEqual(SignalementAnomalie.objects.count(), 35)          # 30 + 5 doublons
        self.assertGreaterEqual(len({s.statut for s in SignalementAnomalie.objects.all()}), 3)
        self.assertGreater(HistoriqueStatut.objects.count(), 35)
        self.assertGreater(PhotoSignalement.objects.count(), 0)
        self.assertGreater(CommentaireSignalement.objects.count(), 0)
        # chaque signalement a au moins sa ligne d'historique « création »
        self.assertEqual(SignalementAnomalie.objects.filter(historique=None).count(), 0)
        # les pages « anomalies liées » fonctionnent sur ces données
        c = self.client
        c.force_login(get_user_model().objects.get(username="admin"))
        g = c.get("/api/signalements/groupes/").json()
        self.assertTrue(g["alertes"] or g["recidivistes"])
        premier = SignalementAnomalie.objects.first()
        self.assertEqual(c.get(f"/api/signalements/{premier.pk}/analyse/").status_code, 200)
        # relancer sans --force ne recrée rien
        call_command("seed_anomalies_riche", nombre=30, stdout=io.StringIO())
        self.assertEqual(SignalementAnomalie.objects.count(), 35)


class StatsParStatutTests(SuiviTestCase):
    def test_compteurs_par_statut(self):
        a, b = self.creer(), self.creer()
        self.client.post(f"/api/signalements/{b}/statut/", {"statut": "RESOLU"}, content_type="application/json")
        d = self.client.get("/api/signalements/stats/").json()
        self.assertEqual(d["par_statut"], {"NOUVEAU": 1, "EN_COURS": 0, "RESOLU": 1, "REJETE": 0})
        self.assertEqual(sum(d["par_statut"].values()), d["total"])
        self.assertTrue(a)


class MerchantAnomalyAccessTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.merchant = user_model.objects.create_user(username="anomaly-merchant")
        self.other_merchant = user_model.objects.create_user(username="other-anomaly-merchant")
        Profil.objects.update_or_create(
            user=self.merchant,
            defaults={"role": Role.COMMERCANT},
        )
        Profil.objects.update_or_create(
            user=self.other_merchant,
            defaults={"role": Role.COMMERCANT},
        )
        self.zone = ZoneGeographique.objects.create(nom="Merchant zone", gouvernorat="Sfax")
        self.own_shop = Commerce.objects.create(
            commercant=self.merchant,
            nom_boutique="Own shop",
            zone=self.zone,
        )
        self.other_shop = Commerce.objects.create(
            commercant=self.other_merchant,
            nom_boutique="Other shop",
            zone=self.zone,
        )
        self.own_report = SignalementAnomalie.objects.create(
            commerce=self.own_shop,
            type_anomalie=TypeAnomalie.AUTRE,
            description="Own merchant report",
        )
        self.other_report = SignalementAnomalie.objects.create(
            commerce=self.other_shop,
            type_anomalie=TypeAnomalie.AUTRE,
            description="Other merchant report",
        )
        self.client = APIClient()
        self.client.force_authenticate(self.merchant)

    def test_merchants_only_see_reports_and_statistics_for_their_shops(self):
        response = self.client.get("/api/signalements/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual([report["id"] for report in response.data], [self.own_report.pk])
        self.assertEqual(
            self.client.get(f"/api/signalements/{self.other_report.pk}/").status_code,
            404,
        )
        self.assertEqual(self.client.get("/api/signalements/stats/").data["total"], 1)
        self.assertEqual(
            self.client.get(f"/api/signalements/{self.own_report.pk}/liees/").data,
            [],
        )
        self.assertEqual(
            self.client.get(f"/api/signalements/{self.own_report.pk}/analyse/").data["liees"],
            [],
        )

    def test_merchants_can_report_only_their_own_shop_and_cannot_read_alerts(self):
        response = self.client.post(
            "/api/signalements/",
            {
                "commerce": self.own_shop.pk,
                "type_anomalie": TypeAnomalie.PRIX_ABUSIF,
                "description": "A report from this merchant",
            },
            format="json",
        )
        self.assertEqual(response.status_code, 201, response.data)
        self.assertIsNone(SignalementAnomalie.objects.get(pk=response.data["id"]).inspecteur)

        other_shop_response = self.client.post(
            "/api/signalements/",
            {
                "commerce": self.other_shop.pk,
                "type_anomalie": TypeAnomalie.PRIX_ABUSIF,
                "description": "A report for another shop",
            },
            format="json",
        )
        self.assertEqual(other_shop_response.status_code, 403)
        self.assertEqual(self.client.get("/api/alertes/").status_code, 403)
        self.assertEqual(self.client.get("/api/signalements/groupes/").status_code, 403)

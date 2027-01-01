"""Données de test communes : de vraies lignes en base, aucune donnée fictive dans l'application."""
import json
from datetime import date, timedelta
from decimal import Decimal
from unittest import mock

from django.contrib.auth import get_user_model
from django.core.cache import cache
from django.test import TestCase, override_settings
from django.utils import timezone

from anomalies.models import SignalementAnomalie, TypeAnomalie
from comptes.models import Profil, Role
from demandes.models import (
    Commerce, DemandeAllocation, LigneDemande, Produit, StatutDemande, ZoneGeographique,
)
from ia import gemini_client, services
from ressources.models import CentreDistribution, RessourceSubventionnee
from stocks.models import Stock

CLE_FACTICE = "CLE-DE-TEST-NE-DOIT-JAMAIS-APPARAITRE-123"
User = get_user_model()


def reponse_gemini(objet):
    return {"candidates": [{"finishReason": "STOP",
                            "content": {"parts": [{"text": json.dumps(objet)}]}}]}


def evaluation_ia(niveau="MOYEN", score=45, **extra):
    base = {"risk_level": niveau, "score": score, "summary": "Résumé de test.",
            "reasons": ["Motif de test"], "recommendations": ["Vérifier l'historique"]}
    base.update(extra)
    return base


@override_settings(GEMINI_API_KEY=CLE_FACTICE, GEMINI_MODEL="modele-test", GEMINI_MAX_RETRIES=0)
class BaseIATest(TestCase):
    """Données : 2 gouvernorats, 2 produits, des commerces avec GPS et des utilisateurs de chaque rôle."""

    def setUp(self):
        cache.clear()  # remet à zéro la limitation de débit
        self.admin = User.objects.create_superuser("admin_t", "admin@example.test", None)
        self.inspecteur = self.utilisateur("inspecteur_t", Role.INSPECTEUR)
        self.grossiste = self.utilisateur("grossiste_t", Role.GROSSISTE)
        self.logisticien = self.utilisateur("logisticien_t", Role.LOGISTICIEN)
        self.commercant = self.utilisateur("commercant_t", Role.COMMERCANT, "Karim", "Ben Salah")

        self.tunis = ZoneGeographique.objects.create(nom="Tunis Centre", gouvernorat="Tunis")
        self.sfax = ZoneGeographique.objects.create(nom="Sfax Sud", gouvernorat="Sfax")
        self.sucre = Produit.objects.create(nom="Sucre", prix_unitaire_legal="1.000", plafond_ministere=100)
        self.huile = Produit.objects.create(nom="Huile", prix_unitaire_legal="3.000", plafond_ministere=50)

        self.commerce = self.nouveau_commerce("Épicerie Secrète du Quartier", self.tunis,
                                              "12 rue du Secret", 36.80, 10.18)
        self.paires = [self.nouveau_commerce(f"Pair {i}", self.tunis, f"adresse pair {i}",
                                             36.81 + i / 100, 10.19) for i in range(3)]
        self.commerce_sfax = self.nouveau_commerce("Commerce Sfax", self.sfax, "route de Gabès", 34.74, 10.76)

    # ---- fabriques ----
    def utilisateur(self, nom, role, prenom="", nom_famille=""):
        user = User.objects.create_user(nom, f"{nom}@example.test", None, first_name=prenom, last_name=nom_famille)  # pas de hachage : inutile ici
        # un signal du module Comptes crée déjà le profil : on le met à jour
        Profil.objects.update_or_create(user=user, defaults={"role": role, "telephone": "20 123 456"})
        return user

    def nouveau_commerce(self, nom, zone, adresse, lat, lng):
        return Commerce.objects.create(commercant=self.commercant, nom_boutique=nom, adresse=adresse,
                                       zone=zone, latitude=lat, longitude=lng)

    def demande(self, commerce, lignes, statut=StatutDemande.EN_ATTENTE, jours=0):
        """Crée une demande avec ses lignes [(produit, quantité)], datée d'il y a `jours` jours."""
        demande = DemandeAllocation.objects.create(commercant=self.commercant, commerce=commerce, statut=statut)
        for produit, quantite in lignes:
            LigneDemande.objects.create(demande=demande, produit=produit, quantite_demandee=quantite)
        DemandeAllocation.objects.filter(pk=demande.pk).update(
            date_demande=timezone.now() - timedelta(days=jours, hours=1))
        return services.charger_demande(demande.pk)

    def lot_central(self, type_ressource, quantite, *, conforme=True, jours_validite=100):
        centre = CentreDistribution.objects.first() or CentreDistribution.objects.create(
            nom="Centre Test", capacite_stockage=100000)
        return RessourceSubventionnee.objects.create(
            centre=centre, id_lot=f"LOT-{RessourceSubventionnee.objects.count() + 1}",
            type_ressource=type_ressource, quantite_totale_lot=Decimal(quantite),
            date_peremption=date.today() + timedelta(days=jours_validite), prix_achat_etat="1.000",
            conforme=conforme)

    def stock(self, commerce, produit, quantite, seuil=0):
        return Stock.objects.create(commerce=commerce, produit=produit, quantite=quantite, seuil_critique=seuil)

    def signalement(self, commerce, type_anomalie=TypeAnomalie.STOCKAGE_EXCESSIF):
        return SignalementAnomalie.objects.create(commerce=commerce, type_anomalie=type_anomalie,
                                                  description="description libre secrète")

    def historique_pairs(self, produit, quantite=20, nb=3, jours=10):
        for commerce in self.paires[:nb]:
            self.demande(commerce, [(produit, quantite)], statut=StatutDemande.ACCEPTEE, jours=jours)

    # ---- Gemini simulé ----
    def gemini(self, *reponses):
        """Remplace le transport réseau : chaque appel consomme une réponse (objet JSON ou tuple (code, corps))."""
        sequence = [r if isinstance(r, tuple) else (200, reponse_gemini(r)) for r in reponses]
        faux = mock.Mock(side_effect=sequence)
        patcher = mock.patch.object(gemini_client, "_requete_http", faux)
        patcher.start()
        self.addCleanup(patcher.stop)
        return faux

    @staticmethod
    def texte_envoye(faux, appel=0):
        """Tout ce qui est parti vers Gemini (consignes + données), pour vérifier l'anonymisation."""
        _, url, payload, cle, _ = faux.call_args_list[appel].args
        return json.dumps(payload, ensure_ascii=False) + url

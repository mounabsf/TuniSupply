"""Endpoints de l'IA. Aucune logique Gemini ici : tout passe par `ia.services`.

Les endpoints GET ne contactent JAMAIS Gemini (ils restent disponibles si l'IA est en panne).
Seuls les POST « analyser » consomment le quota, et ils sont limités par utilisateur.
"""
from django.http import Http404
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle
from rest_framework.views import APIView

from comptes.authentication import SessionAuthentication401
from comptes.models import role_de
from demandes.models import DemandeAllocation, StatutDemande

from . import gemini_client, permissions, schemas, services


class ThrottleAnalyse(UserRateThrottle):
    scope = "ia_analyse"


class VueIA(APIView):
    authentication_classes = [SessionAuthentication401]

    def get_throttles(self):
        return [ThrottleAnalyse()] if self.request.method == "POST" else []

    # ---- lecture de paramètres, avec validation (400 explicite) ----
    @staticmethod
    def _entier(valeurs, nom):
        brut = valeurs.get(nom)
        if brut in (None, ""):
            return None
        try:
            return int(brut)
        except (TypeError, ValueError):
            raise ValidationError({nom: "Doit être un nombre entier."})

    @staticmethod
    def _niveau(valeurs):
        brut = valeurs.get("niveau")
        if brut in (None, ""):
            return None
        try:
            return schemas.normaliser_niveau(brut)
        except ValueError:
            raise ValidationError({"niveau": "Valeurs possibles : FAIBLE, MOYEN, ELEVE, CRITIQUE."})

    @staticmethod
    def _statut(valeurs):
        brut = valeurs.get("statut") or StatutDemande.EN_ATTENTE
        if brut != "TOUS" and brut not in StatutDemande.values:
            raise ValidationError({"statut": "Statut inconnu."})
        return brut

    @staticmethod
    def _limite(valeurs):
        return min(max(VueIA._entier(valeurs, "limite") or 50, 1), 200)

    @staticmethod
    def _booleen(valeurs, nom):
        return str(valeurs.get(nom, "")).lower() in ("1", "true", "oui")

    @property
    def role(self):
        return role_de(self.request.user)


class StatutIAView(VueIA):
    """État de la configuration IA (jamais la clé)."""
    permission_classes = [permissions.roles_autorises(*permissions.ADMIN)]

    def get(self, request):
        return Response({"ia": gemini_client.configuration_publique()})


class AnalyseDemandeView(VueIA):
    permission_classes = [permissions.roles_autorises(*permissions.DEMANDE)]

    def _demande(self, pk):
        try:
            return services.charger_demande(pk)
        except DemandeAllocation.DoesNotExist:
            raise Http404("Demande introuvable.")

    def get(self, request, pk):
        return Response(services.consulter_demande(self._demande(pk), self.role))

    def post(self, request, pk):
        return Response(services.analyser_demande(
            self._demande(pk), request.user, self.role, forcer=self._booleen(request.data, "forcer")))


class ComportementsView(VueIA):
    permission_classes = [permissions.roles_autorises(*permissions.COMPORTEMENT)]

    def get(self, request):
        q = request.query_params
        return Response(services.lister_comportements(
            self.role, statut=self._statut(q), produit_id=self._entier(q, "produit"),
            gouvernorat=q.get("gouvernorat") or None, niveau=self._niveau(q), limite=self._limite(q)))


class ComportementsAnalyserView(VueIA):
    permission_classes = [permissions.roles_autorises(*permissions.COMPORTEMENT)]

    def post(self, request):
        d = request.data
        ids = d.get("demande_ids")
        if ids is not None:
            if (not isinstance(ids, list) or len(ids) > 50
                    or not all(isinstance(i, int) and not isinstance(i, bool) for i in ids)):
                raise ValidationError({"demande_ids": "Liste de 50 identifiants entiers au maximum."})
        return Response(services.analyser_comportements(
            request.user, self.role, statut=self._statut(d), produit_id=self._entier(d, "produit"),
            gouvernorat=d.get("gouvernorat") or None, niveau=self._niveau(d), ids=ids or None,
            forcer=self._booleen(d, "forcer")))


class PenurieView(VueIA):
    permission_classes = [permissions.roles_autorises(*permissions.PENURIE)]

    def get(self, request):
        q = request.query_params
        return Response(services.evaluer_penurie(
            self.role, gouvernorat=q.get("gouvernorat") or None,
            produit_id=self._entier(q, "produit"), niveau=self._niveau(q)))


class PenurieAnalyserView(VueIA):
    permission_classes = [permissions.roles_autorises(*permissions.PENURIE)]

    def post(self, request):
        d = request.data
        return Response(services.analyser_penurie(
            request.user, self.role, gouvernorat=d.get("gouvernorat") or None,
            produit_id=self._entier(d, "produit"), forcer=self._booleen(d, "forcer")))


class SyntheseView(VueIA):
    permission_classes = [permissions.roles_autorises(*permissions.CENTRE)]

    def get(self, request):
        q = request.query_params
        return Response(services.synthese(self.role, produit_id=self._entier(q, "produit"),
                                          gouvernorat=q.get("gouvernorat") or None))


class HistoriqueView(VueIA):
    permission_classes = [permissions.roles_autorises(*permissions.CENTRE)]

    def get(self, request):
        q = request.query_params
        type_analyse = q.get("type") or None
        if type_analyse and type_analyse not in ("DEMANDE", "COMPORTEMENT", "PENURIE"):
            raise ValidationError({"type": "Valeurs possibles : DEMANDE, COMPORTEMENT, PENURIE."})
        return Response(services.historique(
            self.role, type_analyse=type_analyse, produit_id=self._entier(q, "produit"),
            gouvernorat=q.get("gouvernorat") or None, niveau=self._niveau(q), limite=self._limite(q)))

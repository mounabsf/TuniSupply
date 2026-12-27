"""Permissions par rôle (rôles réels du module Comptes : comptes.models.Role)."""
from rest_framework.permissions import BasePermission

from comptes.models import Role, role_de

# Qui peut voir quoi :
DEMANDE = (Role.ADMIN, Role.INSPECTEUR, Role.GROSSISTE)             # analyse d'une demande
COMPORTEMENT = (Role.ADMIN, Role.INSPECTEUR)                        # comportements spéculatifs
PENURIE = (Role.ADMIN, Role.INSPECTEUR, Role.GROSSISTE, Role.LOGISTICIEN)  # risque de pénurie
CENTRE = (Role.ADMIN, Role.INSPECTEUR, Role.GROSSISTE)              # synthèse et historique
ADMIN = (Role.ADMIN,)                                               # état de la configuration IA
# Le commerçant n'a accès à aucune analyse : elles portent justement sur son comportement.


def roles_autorises(*roles):
    """Fabrique une permission DRF. Anonyme -> 401 (via SessionAuthentication401), autre rôle -> 403."""

    class RolesAutorises(BasePermission):
        message = "Votre rôle n'a pas accès à cette analyse."

        def has_permission(self, request, view):
            return role_de(request.user) in roles

    return RolesAutorises

from rest_framework.permissions import BasePermission, SAFE_METHODS

from comptes.models import Role, role_de


class InventoryPermission(BasePermission):
    message = "La gestion de l’inventaire est réservée aux administrateurs et grossistes."

    def has_permission(self, request, view):
        role = role_de(request.user)
        if role in (Role.ADMIN, Role.GROSSISTE):
            return True
        return role in (Role.COMMERCANT, Role.INSPECTEUR) and request.method in SAFE_METHODS

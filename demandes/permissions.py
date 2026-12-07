from rest_framework.permissions import SAFE_METHODS, BasePermission

from comptes.models import Role, role_de


class AdminOrReadOnly(BasePermission):
    message = "Seuls les administrateurs peuvent modifier le catalogue."

    def has_permission(self, request, view):
        return request.method in SAFE_METHODS or role_de(request.user) == Role.ADMIN

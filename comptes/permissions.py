from rest_framework.permissions import BasePermission

from .models import Role, role_de


class IsAdminRole(BasePermission):
    message = "Réservé aux administrateurs."

    def has_permission(self, request, view):
        return role_de(request.user) == Role.ADMIN


class IsAdminOrLogistician(BasePermission):
    message = "Réservé aux administrateurs et aux logisticiens."

    def has_permission(self, request, view):
        return role_de(request.user) in (Role.ADMIN, Role.LOGISTICIEN)


class IsAdminOrInspector(BasePermission):
    message = "Réservé aux administrateurs et aux inspecteurs."

    def has_permission(self, request, view):
        return role_de(request.user) in (Role.ADMIN, Role.INSPECTEUR)

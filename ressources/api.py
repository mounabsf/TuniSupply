from decimal import Decimal

from django.db.models.deletion import ProtectedError
from django.db.models import DecimalField, OuterRef, Subquery, Sum, Value
from django.db.models.functions import Coalesce
from django.utils import timezone
from rest_framework import viewsets
from rest_framework.decorators import action
from rest_framework.permissions import BasePermission
from rest_framework.response import Response

from comptes.authentication import SessionAuthentication401
from comptes.models import Role, role_de
from comptes.permissions import IsAdminOrLogistician
from logistique.models import OperationRessource, StatutOperation
from .models import CentreDistribution, EtatLot, RessourceSubventionnee
from .serializers import CentreDistributionSerializer, RessourceSubventionneeSerializer


class RessourcePermission(BasePermission):
    message = "Vous ne pouvez consulter que les disponibilités publiques aux commerçants."

    def has_permission(self, request, view):
        role = role_de(request.user)
        if role in (Role.ADMIN, Role.LOGISTICIEN):
            return True
        return (
            role == Role.COMMERCANT
            and view.action == "disponibilite"
            and request.method in ("GET", "HEAD")
        )


class RessourceSubventionneeViewSet(viewsets.ModelViewSet):
    """CRUD des lots : ajouter, modifier (quantité/prix), consulter, supprimer."""
    serializer_class = RessourceSubventionneeSerializer
    authentication_classes = [SessionAuthentication401]
    permission_classes = [RessourcePermission]

    def get_queryset(self):
        nombre_decimal = DecimalField(max_digits=12, decimal_places=2)
        reservations = (
            OperationRessource.objects.filter(
                ressource_id=OuterRef("pk"),
                consommee=False,
                operation__statut_livraison__in=[
                    StatutOperation.PLANIFIEE,
                    StatutOperation.EN_COURS,
                ],
            )
            .order_by()
            .values("ressource_id")
            .annotate(total=Sum("quantite"))
            .values("total")[:1]
        )
        qs = (
            RessourceSubventionnee.objects.select_related("centre", "livraison__fournisseur")
            .annotate(
                quantite_reservee=Coalesce(
                    Subquery(reservations, output_field=nombre_decimal),
                    Value(Decimal("0"), output_field=nombre_decimal),
                    output_field=nombre_decimal,
                )
            )
            .order_by("-pk")
        )
        params = self.request.query_params

        centre = params.get("centre")
        if centre and centre.isdigit():
            qs = qs.filter(centre_id=centre)

        etat = params.get("etat")
        aujourdhui = timezone.localdate()
        if etat == EtatLot.PERIME:
            qs = qs.filter(date_peremption__lt=aujourdhui)
        elif etat == EtatLot.NON_CONFORME:
            qs = qs.filter(conforme=False).exclude(date_peremption__lt=aujourdhui)
        elif etat == EtatLot.CONFORME:
            qs = qs.filter(conforme=True).exclude(date_peremption__lt=aujourdhui)
        return qs

    def destroy(self, request, *args, **kwargs):
        lot = self.get_object()
        try:
            self.perform_destroy(lot)
        except ProtectedError:
            return Response(
                {"detail": "Ce lot est lié à une livraison fournisseur ou à une opération et ne peut pas être supprimé."},
                status=400,
            )
        return Response(status=204)

    @action(detail=False, methods=["get"])
    def resume(self, request):
        """Chiffres globaux, tous centres confondus (pour le tableau de bord)."""
        lots = list(RessourceSubventionnee.objects.select_related("centre"))
        return Response({
            "nb_lots": len(lots),
            "nb_conformes": sum(1 for l in lots if l.etat == EtatLot.CONFORME),
            "nb_non_conformes": sum(1 for l in lots if l.etat == EtatLot.NON_CONFORME),
            "nb_perimes": sum(1 for l in lots if l.etat == EtatLot.PERIME),
            "valeur_totale": sum((l.valeur_totale for l in lots), 0),
        })

    @action(detail=False, methods=["get"], url_path="disponibilite")
    def disponibilite(self, request):
        """Disponibilités indicatives, agrégées par centre et produit, sans détail de lot."""
        lots = self.get_queryset().filter(
            conforme=True,
            date_peremption__gte=timezone.localdate(),
        ).values(
            "centre_id",
            "centre__nom",
            "type_ressource",
            "quantite_totale_lot",
            "quantite_reservee",
        )
        disponibilites = {}
        for lot in lots:
            cle = (lot["centre_id"], lot["centre__nom"], lot["type_ressource"])
            disponible = max(
                Decimal("0"),
                lot["quantite_totale_lot"] - lot["quantite_reservee"],
            )
            disponibilites[cle] = disponibilites.get(cle, Decimal("0")) + disponible

        return Response([
            {
                "centre_id": centre_id,
                "centre_nom": centre_nom,
                "type_ressource": type_ressource,
                "quantite_disponible": quantite,
            }
            for (centre_id, centre_nom, type_ressource), quantite
            in sorted(disponibilites.items(), key=lambda item: (item[0][1], item[0][2]))
        ])


class CentreDistributionViewSet(viewsets.ReadOnlyModelViewSet):
    queryset = CentreDistribution.objects.all()
    serializer_class = CentreDistributionSerializer
    authentication_classes = [SessionAuthentication401]
    permission_classes = [IsAdminOrLogistician]
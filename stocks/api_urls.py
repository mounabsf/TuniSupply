from django.urls import path
from rest_framework.routers import DefaultRouter

from .api import (
    AffectationStockView,
    InventairePhysiqueViewSet,
    MouvementStockViewSet,
    StockViewSet,
)

router = DefaultRouter()
router.register("mouvements", MouvementStockViewSet, basename="mouvement-stock")
router.register("inventaires", InventairePhysiqueViewSet, basename="inventaire-stock")
router.register("", StockViewSet, basename="stock")

urlpatterns = [
    path("affectations/apercu/", AffectationStockView.as_view(), name="affectations-apercu"),
    path("affectations/appliquer/", AffectationStockView.as_view(), name="affectations-appliquer"),
    *router.urls,
]

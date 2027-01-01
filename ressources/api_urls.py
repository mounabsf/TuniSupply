from django.urls import include, path
from rest_framework.routers import DefaultRouter
from . import api

router = DefaultRouter()
router.register("lots", api.RessourceSubventionneeViewSet, basename="api-lot")
router.register("centres", api.CentreDistributionViewSet, basename="api-centre")
router.register("seuils", api.SeuilStockViewSet, basename="api-seuil")
router.register("analyse", api.RessourceAnalyseViewSet, basename="api-analyse")

urlpatterns = [
    path("alertes/", api.RessourceAnalyseViewSet.as_view({"get": "alertes"})),
    path("incoherences/", api.RessourceAnalyseViewSet.as_view({"get": "incoherences"})),
    path("", include(router.urls)),
]
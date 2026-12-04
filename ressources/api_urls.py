from django.urls import include, path
from rest_framework.routers import DefaultRouter
from . import api

router = DefaultRouter()
router.register("lots", api.RessourceSubventionneeViewSet, basename="api-lot")
router.register("centres", api.CentreDistributionViewSet, basename="api-centre")
router.register("seuils", api.SeuilStockViewSet, basename="api-seuil")

urlpatterns = [
    path("alertes/", api.AlertesPenurieView.as_view(), name="api-alertes-penurie"),
    path("incoherences/", api.IncoherencesVolumeView.as_view(), name="api-incoherences-volume"),
    path("", include(router.urls)),
]
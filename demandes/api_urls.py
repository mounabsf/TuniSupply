from django.urls import include, path
from rest_framework.routers import DefaultRouter
from . import api
from .views import AvanceeMenuList, AvanceeDetail
router = DefaultRouter()
router.register("demandes", api.DemandeViewSet, basename="api-demande")
router.register("produits", api.ProduitViewSet, basename="api-produit")
router.register("commerces", api.CommerceViewSet, basename="api-commerce")

urlpatterns = [
    path("regroupement/", api.regroupement),
    path("affectation-stocks/", api.affectation_stocks),
    path("", include(router.urls)),
     path("avancees/", AvanceeMenuList.as_view()),
    path("avancees/<slug:slug>/", AvanceeDetail.as_view()),
]
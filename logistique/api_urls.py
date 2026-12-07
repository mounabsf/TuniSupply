from rest_framework.routers import SimpleRouter  # type: ignore[reportMissingImports]

from .api import LogisticienViewSet, OperationLogistiqueViewSet, ZoneDesserteViewSet

router = SimpleRouter()
router.register("operations", OperationLogistiqueViewSet, basename="api-operation")
router.register("logisticiens", LogisticienViewSet, basename="api-logisticien")
router.register("zones-desservies", ZoneDesserteViewSet, basename="api-zone-desserte")

urlpatterns = router.urls

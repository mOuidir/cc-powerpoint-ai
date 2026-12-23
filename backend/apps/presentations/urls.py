from rest_framework.routers import SimpleRouter

from apps.presentations.views import PresentationViewSet

router = SimpleRouter(trailing_slash=False)
router.register("presentations", PresentationViewSet, basename="presentation")

urlpatterns = router.urls

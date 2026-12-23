from django.contrib import admin
from django.urls import include, path
from drf_spectacular.views import SpectacularAPIView, SpectacularSwaggerView

from apps.core.views import health

urlpatterns = [
    path("health/", health, name="health"),
    path("admin/", admin.site.urls),
    # OpenAPI: raw schema + Swagger explorer (handy to see what the agent can call).
    path("api/schema/", SpectacularAPIView.as_view(), name="schema"),
    path("api/schema/swagger-ui/", SpectacularSwaggerView.as_view(url_name="schema"), name="swagger-ui"),
    path("api/v1/", include("apps.users.urls")),
    path("api/v1/chat/", include("apps.chat.urls")),
    path("api/v1/", include("apps.documents.urls")),
    path("api/v1/", include("apps.library.urls")),
    path("api/v1/", include("apps.tasks.urls")),
    path("api/v1/", include("apps.presentations.urls")),
]

from core.admin import site
from django.urls import include, path

urlpatterns = [
    path("admin/", site.urls),
    path("api/v1/", include("core.urls")),
]

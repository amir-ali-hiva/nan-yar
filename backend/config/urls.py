from core.admin import site
from core.courier import Issue, collection, correct_collection, page
from django.urls import include, path

urlpatterns = [
    path("courier/collection/record/", collection),
    path("courier/collection/correct/", correct_collection),
    path("courier/<slug:secret>/", page),
    path("api/v1/purchases/<int:pk>/courier", Issue.as_view()),
    path("admin/", site.urls),
    path("api/v1/", include("core.urls")),
]

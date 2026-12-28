from django.urls import path

from . import identity, views

urlpatterns = [
    path("auth/start", identity.Start.as_view()),
    path("auth/verify", identity.Verify.as_view()),
    path("auth/logout", identity.Logout.as_view()),
    path("profile", views.Profile.as_view()),
    path("catalog", views.Catalog.as_view()),
    path("purchases", views.Purchases.as_view()),
    path("purchases/<int:pk>/actions", views.Action.as_view()),
    path("seller", views.Dashboard.as_view()),
]

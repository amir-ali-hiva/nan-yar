from django.urls import path

from . import identity, payments, seller, views
from .location import DeliveryQuotes
from .moderation import ChallengeDecision
from .ownership import Ownership
from .reports import SellerReport
from .reviews import Complaints, Evaluate, Feedback, OlderComments
from .staff import Staff
from .support import ExceptionalAccess

urlpatterns = [
    path("auth/start", identity.Start.as_view()),
    path("auth/verify", identity.Verify.as_view()),
    path("auth/access", identity.AccessState.as_view()),
    path("auth/logout-all", identity.LogoutAll.as_view()),
    path("auth/logout", identity.Logout.as_view()),
    path("profile", views.Profile.as_view()),
    path("addresses", seller.Addresses.as_view()),
    path("purchases/<int:pk>/access", ExceptionalAccess.as_view()),
    path("purchases/<int:pk>/complaints", Complaints.as_view()),
    path("moderation/<int:pk>", ChallengeDecision.as_view()),
    path("feedback/<int:pk>/<str:action>", Feedback.as_view()),
    path("catalog/<int:pk>/comments", OlderComments.as_view()),
    path("catalog", views.Catalog.as_view()),
    path("cart", views.Cart.as_view()),
    path("purchases/<int:pk>", views.PurchaseDetail.as_view()),
    path("delivery-quotes/<int:pk>", DeliveryQuotes.as_view()),
    path("quote/options", views.QuoteOptions.as_view()),
    path("quote", views.Quote.as_view()),
    path("purchases", views.Purchases.as_view()),
    path("purchases/<int:pk>/reconcile", seller.Reconcile.as_view()),
    path("purchases/<int:pk>/move-preview", views.MovePreview.as_view()),
    path("purchases/<int:pk>/actions", views.Action.as_view()),
    path("purchases/<int:pk>/reviews", Evaluate.as_view()),
    path("purchases/<int:pk>/payment/<str:action>", payments.Payments.as_view()),
    path("ownership", Ownership.as_view()),
    path("staff", Staff.as_view()),
    path("seller", views.Dashboard.as_view()),
    path("seller/apply", seller.Apply.as_view()),
    path("seller/<int:pk>/report", SellerReport.as_view()),
    path("seller/<int:pk>/<str:action>", seller.Manage.as_view()),
    path("notifications", seller.Inbox.as_view()),
]

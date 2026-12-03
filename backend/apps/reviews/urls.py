from django.urls import path

from .views import OwnReviewView, ProductReviewsView

app_name = "reviews"

urlpatterns = [
    path("products/<slug:slug>/reviews/", ProductReviewsView.as_view(), name="product-reviews"),
    path("products/<slug:slug>/reviews/mine/", OwnReviewView.as_view(), name="own-review"),
]

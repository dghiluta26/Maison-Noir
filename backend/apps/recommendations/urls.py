from django.urls import path

from .views import RecommendationsView

app_name = "recommendations"

urlpatterns = [
    path("products/<slug:slug>/recommendations/", RecommendationsView.as_view(), name="product-recommendations"),
]

from django.urls import path

from .views import DashboardAnalyticsAPIView, DashboardOverviewAPIView

urlpatterns = [
    path("overview/", DashboardOverviewAPIView.as_view(), name="dashboard-overview"),
    path("analytics/", DashboardAnalyticsAPIView.as_view(), name="dashboard-analytics"),
]

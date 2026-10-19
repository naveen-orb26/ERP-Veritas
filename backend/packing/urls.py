from django.urls import path
from .views import InspectionPrefillView
from .views import InspectionViewSet
urlpatterns = [

    path(
        "inspection/prefill/",
        InspectionPrefillView.as_view(),
        name="inspection-prefill",
    ),

    path(
            "inspection/detail/",
            InspectionPrefillView.as_view(),
            name="inspection-prefill",
        ),
        
]
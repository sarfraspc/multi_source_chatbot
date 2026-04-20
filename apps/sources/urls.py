from django.urls import path
from apps.sources.views import SourceListView

app_name = "sources"

urlpatterns = [
    path("", SourceListView.as_view(), name="list"),
]
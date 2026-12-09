from django.urls import path

from . import views

urlpatterns = [
    path("tests/", views.TestRunListCreateView.as_view(), name="testrun-list-create"),
    path("tests/<uuid:pk>/", views.TestRunDetailView.as_view(), name="testrun-detail"),
    path(
        "tests/<uuid:pk>/cancel/",
        views.TestRunCancelView.as_view(),
        name="testrun-cancel",
    ),
]
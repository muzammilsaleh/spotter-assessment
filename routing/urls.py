from django.urls import path
from django.views.generic import RedirectView

from routing.views import RouteFuelPlanView, map_view

urlpatterns = [
    path("", RedirectView.as_view(url="/map/", permanent=False), name="home"),
    path("api/route/", RouteFuelPlanView.as_view(), name="route-fuel-plan"),
    path("map/", map_view, name="route-map"),
]

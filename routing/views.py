import json

from django.shortcuts import render
from rest_framework import status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from routing.services.planner import PlanError, build_route_plan


def _extract_locations(request: Request) -> tuple[str | None, str | None]:
    start = request.data.get("start") or request.query_params.get("start")
    finish = (
        request.data.get("finish")
        or request.data.get("end")
        or request.query_params.get("finish")
        or request.query_params.get("end")
    )
    return start, finish


class RouteFuelPlanView(APIView):
    """
    POST/GET /api/route/

    Inputs:
      start  - USA location (address/city) or "lat,lon"
      finish - USA location (address/city) or "lat,lon"

    Returns route GeoJSON, optimal fuel stops, and total fuel cost.
    """

    authentication_classes: list = []
    permission_classes: list = []

    def get(self, request: Request) -> Response:
        return self._handle(request)

    def post(self, request: Request) -> Response:
        return self._handle(request)

    def _handle(self, request: Request) -> Response:
        start, finish = _extract_locations(request)
        if not start or not finish:
            return Response(
                {
                    "error": "Both 'start' and 'finish' are required.",
                    "example": {
                        "start": "Chicago, IL",
                        "finish": "Dallas, TX",
                    },
                },
                status=status.HTTP_400_BAD_REQUEST,
            )

        try:
            result = build_route_plan(str(start), str(finish))
        except PlanError as exc:
            return Response({"error": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

        # Absolute map page URL for convenience.
        map_path = request.build_absolute_uri(
            f"/map/?start={start}&finish={finish}"
        )
        result["route"]["interactive_map_url"] = map_path
        return Response(result)


def map_view(request):
    """Leaflet map page showing the route and recommended fuel stops."""
    start = request.GET.get("start", "")
    finish = request.GET.get("finish", "")
    error = None
    plan = None

    if start and finish:
        try:
            plan = build_route_plan(start, finish)
        except PlanError as exc:
            error = str(exc)

    return render(
        request,
        "routing/map.html",
        {
            "start": start,
            "finish": finish,
            "plan": plan,
            "plan_json": json.dumps(plan) if plan else "null",
            "error": error,
        },
    )

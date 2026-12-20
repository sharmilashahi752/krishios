from django.shortcuts import get_object_or_404
from rest_framework.decorators import api_view
from rest_framework.response import Response

from farms.models import Farm

from .districts import DISTRICTS
from .services import farm_weather


@api_view(["GET"])
def farm_weather_view(request, farm_id):
    """Forecast and crop warnings. Every member sees it, workers too: it has no money in it."""
    farm = get_object_or_404(Farm, id=farm_id, organization__memberships__user=request.user)
    return Response(farm_weather(farm))


@api_view(["GET"])
def districts(request):
    return Response([{"name": d.name, "name_ne": d.name_ne} for d in DISTRICTS])

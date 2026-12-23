from django.db import connection
from django.http import JsonResponse


def health(request):
    """For the hosting service: 200 when the site and its database answer."""
    try:
        with connection.cursor() as c:
            c.execute("SELECT 1")
    except Exception:
        return JsonResponse({"status": "database unreachable"}, status=503)
    return JsonResponse({"status": "ok"})

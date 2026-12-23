"""Errors of the server and of the pages, for the platform admin.

Errors are grouped by where they happened, and what people typed is left out: an error of the
server is kept as its kind and the line of code, one of a page without numbers and quoted words."""
import re
import traceback
from pathlib import Path

from django.conf import settings
from django.db import transaction
from django.db.models import F
from django.utils import timezone
from rest_framework import serializers
from rest_framework.decorators import api_view, throttle_classes
from rest_framework.exceptions import PermissionDenied
from rest_framework.generics import get_object_or_404
from rest_framework.response import Response

from config.throttles import ReportThrottle

from .models import Problem

MAX_DIFFERENT = 500  # a flood of made-up reports must not fill the database


def clean(text, length):
    text = re.sub(r"\"[^\"]*\"|'[^']*'|“[^”]*”|`[^`]*`", "“…”", str(text))
    text = re.sub(r"\S+@\S+", "…", text)
    return re.sub(r"\d+", "0", " ".join(text.split()))[:length]


def record(source, place, error):
    now = timezone.now()
    with transaction.atomic():
        same = Problem.objects.filter(source=source, place=place, error=error)
        if same.update(count=F("count") + 1, last_seen=now, solved_at=None):  # it came back
            return
        if Problem.objects.count() < MAX_DIFFERENT:
            Problem.objects.get_or_create(source=source, place=place, error=error, defaults={"last_seen": now})


def where(tb):
    """The last line of our own code that the error went through."""
    own = [f for f in traceback.extract_tb(tb) if _own(f.filename)]
    f = own[-1] if own else (traceback.extract_tb(tb) or [None])[-1]
    return f"{Path(f.filename).name}:{f.lineno} {f.name}" if f else ""


def _own(filename):
    path = Path(filename)
    return path.is_relative_to(settings.BASE_DIR) and "site-packages" not in path.parts


def from_log(entry):
    """Every logged error that has an exception, also those of the scheduled jobs."""
    request = getattr(entry, "request", None)
    place = f"{request.method} {request.path}" if request is not None else entry.name
    record(Problem.Source.SERVER, clean(place, 200), f"{entry.exc_info[0].__name__} at {where(entry.exc_info[2])}"[:300])


class ReportSerializer(serializers.Serializer):
    page = serializers.CharField(max_length=2000)
    error = serializers.CharField(max_length=5000)


@api_view(["POST"])
@throttle_classes([ReportThrottle])
def report(request):
    """A page of the website broke in somebody's browser."""
    s = ReportSerializer(data=request.data)
    s.is_valid(raise_exception=True)
    record(Problem.Source.PAGE, clean(s.validated_data["page"].split("?")[0], 200), clean(s.validated_data["error"], 300))
    return Response(status=204)


def _staff(request):
    if not request.user.is_staff:
        raise PermissionDenied("Platform admins only.")


@api_view(["GET"])
def admin_problems(request):
    _staff(request)
    fields = ("id", "source", "place", "error", "count", "first_seen", "last_seen")
    return Response(list(Problem.objects.filter(solved_at=None).order_by("-last_seen").values(*fields)[:100]))


@api_view(["POST"])
def admin_problem_solved(request, problem_id):
    """Takes it off the list. It comes back when the error happens again."""
    _staff(request)
    p = get_object_or_404(Problem, id=problem_id)
    p.solved_at = timezone.now()
    p.save(update_fields=["solved_at"])
    return Response(status=204)

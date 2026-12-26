"""Base viewset for records that belong to a farm (and so to an organization)."""
import functools

from django.db import transaction
from rest_framework import viewsets
from rest_framework.exceptions import ValidationError
from rest_framework.request import Request
from rest_framework.response import Response

from accounts.models import Membership, SentOnce
from accounts.permissions import EDITORS, WORKER, audit, changes_since, require_role, snapshot


def _farm_id(parent):
    """The farm a parent record (farm, crop cycle, stock item or loan) belongs to."""
    return getattr(parent, "farm_id", parent.pk)


class AlreadySent(Exception):
    pass


def _key(request):
    key = request.headers.get("Idempotency-Key", "")
    if len(key) > 64:
        raise ValidationError("The Idempotency-Key is too long.")
    return key


def _mark(user, key):
    """Use up the record's number, inside the transaction that saves the record."""
    if key and not SentOnce.objects.get_or_create(user=user, key=key)[1]:
        raise AlreadySent


def once(view):
    """For a view that saves records but is not a plain create: the same number is saved once. Put it under
    @api_view or @action."""

    @functools.wraps(view)
    def run(*args, **kwargs):
        request = next(a for a in args if isinstance(a, Request))
        key = _key(request)
        if not key:
            return view(*args, **kwargs)
        try:
            with transaction.atomic():  # a refused record gives its number back
                _mark(request.user, key)
                return view(*args, **kwargs)
        except AlreadySent:
            return Response({"detail": "Already saved."})

    return run


class OrgScopedViewSet(viewsets.ModelViewSet):
    """Only shows records from the user's organizations and checks the
    user's role before any write.

    Subclasses set:
      org_lookup  - ORM path from the model to organization_id, e.g. "farm__organization_id"
      write_roles - roles allowed to create/update/delete (default owner+manager)
    """

    org_lookup = "farm__organization_id"
    write_roles = EDITORS
    read_roles = EDITORS | {WORKER}
    # True when perform_create is slow. It then calls mark_sent() where it saves, so that the
    # database is not locked for everyone during the slow part.
    marks_sent_itself = False

    def get_queryset(self):
        qs = super().get_queryset()
        orgs = Membership.objects.filter(user=self.request.user, role__in=self.read_roles).values_list(
            "organization_id", flat=True
        )
        return qs.filter(**{f"{self.org_lookup}__in": orgs})

    # --- helpers -------------------------------------------------------
    def org_id_of(self, obj):
        value = obj
        for part in self.org_lookup.split("__"):
            value = getattr(value, part)
        return value

    def org_id_from_data(self, validated):
        """Find the organization of a record that is about to be created."""
        first, *rest = self.org_lookup.split("__")
        parent = validated.get(first)
        if parent is None:
            raise ValidationError({first: "This field is required."})
        value = parent
        for part in rest:
            value = getattr(value, part)
        return value

    # --- writes --------------------------------------------------------
    def create(self, request, *args, **kwargs):
        key = _key(request)
        if not key:
            return super().create(request, *args, **kwargs)
        if SentOnce.objects.filter(user=request.user, key=key).exists():
            return Response({"detail": "Already saved."})
        try:
            if self.marks_sent_itself:
                return super().create(request, *args, **kwargs)
            # A refused record rolls this back, so it can be corrected and sent again.
            with transaction.atomic():
                self.mark_sent()
                return super().create(request, *args, **kwargs)
        except AlreadySent:  # the same record arrived twice at the same moment
            return Response({"detail": "Already saved."})

    def mark_sent(self):
        _mark(self.request.user, _key(self.request))

    @transaction.atomic
    def perform_create(self, serializer):
        org_id = self.org_id_from_data(serializer.validated_data)
        require_role(self.request.user, org_id, self.write_roles)
        obj = serializer.save(**self.extra_save_kwargs())
        audit(self.request.user, org_id, "create", obj, str(obj))

    @transaction.atomic
    def perform_update(self, serializer):
        org_id = self.org_id_of(serializer.instance)
        require_role(self.request.user, org_id, self.write_roles)
        parent = self.org_lookup.split("__")[0]
        if parent in serializer.validated_data:
            if self.org_id_from_data(serializer.validated_data) != org_id:
                raise ValidationError("Records cannot be moved to another organization.")
            # Its crop cycle, stock or payments would stay behind on the old farm.
            if _farm_id(serializer.validated_data[parent]) != _farm_id(getattr(serializer.instance, parent)):
                raise ValidationError("Records cannot be moved to another farm.")
        before = snapshot(serializer.instance)
        obj = serializer.save()
        obj.refresh_from_db()  # so a typed 100 and a stored 100.00 are not a change
        changes = changes_since(before, obj)
        if changes:
            audit(self.request.user, org_id, "update", obj, str(obj), changes)

    @transaction.atomic
    def perform_destroy(self, instance):
        org_id = self.org_id_of(instance)
        require_role(self.request.user, org_id, self.write_roles)
        audit(self.request.user, org_id, "delete", instance, str(instance))
        instance.delete()

    def extra_save_kwargs(self):
        return {}

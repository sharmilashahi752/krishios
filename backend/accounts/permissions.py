"""Tenant and role checks shared by every app.

Roles inside an organization:
  owner   - everything, including members
  manager - planning, records and reports
  worker  - read farm data, update assigned tasks, log activities
Platform admins (Django is_staff) manage crop reference data.
"""
from rest_framework import permissions
from rest_framework.exceptions import PermissionDenied

from .models import AuditLog, Membership

OWNER = Membership.Role.OWNER
MANAGER = Membership.Role.MANAGER
WORKER = Membership.Role.WORKER
EDITORS = {OWNER, MANAGER}


def role_in(user, organization_id):
    if not user.is_authenticated:
        return None
    return (
        Membership.objects.filter(user=user, organization_id=organization_id)
        .values_list("role", flat=True)
        .first()
    )


def require_role(user, organization_id, allowed):
    role = role_in(user, organization_id)
    if role is None:
        # Do not reveal whether the record exists in another tenant.
        raise PermissionDenied("You are not a member of this organization.")
    if role not in allowed:
        raise PermissionDenied(f"Your role ({role}) cannot do this.")
    return role


def org_ids_for(user):
    return Membership.objects.filter(user=user).values_list("organization_id", flat=True)


def audit(user, organization_id, action, obj, summary=""):
    AuditLog.objects.create(
        organization_id=organization_id,
        user=user if user.is_authenticated else None,
        action=action,
        model=obj.__class__.__name__,
        object_id=str(obj.pk),
        summary=summary[:255],
    )


class IsStaffOrReadOnly(permissions.BasePermission):
    def has_permission(self, request, view):
        if request.method in permissions.SAFE_METHODS:
            return request.user.is_authenticated
        return request.user.is_staff

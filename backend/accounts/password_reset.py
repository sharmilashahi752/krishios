"""Forgotten passwords without email: many workers have no address, so a person who knows
them hands over a one-time code. They type it with their username and choose a new password.

Who may make a code:
  farm owner     - for a manager or worker who belongs to that business only. Anyone else could
                   lead the owner into another business.
  platform admin - for everyone except other platform admins, after checking who is asking.
"""
import secrets
from datetime import timedelta

from django.contrib.auth.hashers import check_password, make_password
from django.db import transaction
from django.db.models import F
from django.utils import timezone

from .models import FirstPassword, Membership, ResetCode

LETTERS = "ABCDEFGHJKMNPQRSTUVWXYZ23456789"  # none that look alike, such as O and 0
VALID_FOR = timedelta(hours=24)
MAX_TRIES = 5


def owner_may_reset(membership):
    user = membership.user
    return (membership.role != Membership.Role.OWNER and not user.is_staff and user.is_active
            and user.memberships.count() == 1 and not user.invitations.exists())


def make_code(user):
    """A new code replaces the old one."""
    code = "".join(secrets.choice(LETTERS) for _ in range(8))
    expires = timezone.now() + VALID_FOR
    ResetCode.objects.update_or_create(
        user=user, defaults={"code_hash": make_password(code), "expires_at": expires, "wrong_tries": 0})
    return {"username": user.username, "code": f"{code[:4]}-{code[4:]}", "expires_at": expires}


def check_code(user, code):
    """Counts the try before checking it, so guessing many at once does not help."""
    tries = ResetCode.objects.filter(user=user, expires_at__gt=timezone.now(), wrong_tries__lt=MAX_TRIES)
    if user is None or not user.is_active or not tries.update(wrong_tries=F("wrong_tries") + 1):
        make_password(code)  # as slow as a real check, so the answer time tells nothing
        return False
    return check_password("".join(c for c in code.upper() if c.isalnum()), user.reset_code.code_hash)


@transaction.atomic
def set_password(user, password):
    user.set_password(password)
    user.save(update_fields=["password"])
    FirstPassword.objects.filter(user=user).delete()
    ResetCode.objects.filter(user=user).delete()
    user.push_devices.all().delete()  # the device in use signs up again by itself

"""Two-step sign-in: the password and then a six-digit code from an app on the person's phone
(RFC 6238, as in Google Authenticator). It works without internet on the phone and costs nothing.

The secret must be read to check a code, so it is stored encrypted with a key made from SECRET_KEY.
Eight recovery codes work once each when the phone is lost. They are random, so a fingerprint made with
the same server secret protects them; password hashing would take seconds for eight.
After SECRET_KEY changes neither works: `manage.py two_step_off <username>`."""
import base64
import hashlib
import hmac
import secrets
import time
from urllib.parse import quote, urlencode

from cryptography.fernet import Fernet, InvalidToken
from django.conf import settings
from django.core.cache import cache
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import Throttled

from .models import TwoStep
from .password_reset import LETTERS

STEP_S = 30
RECOVERY_CODES = 8
MAX_WRONG, WAIT_S = 10, 15 * 60


def _key():
    return hmac.new(settings.SECRET_KEY.encode(), b"krishios two-step sign-in", hashlib.sha256).digest()


def _box():
    return Fernet(base64.urlsafe_b64encode(_key()))


def _print(user_id, code):
    return hmac.new(_key(), f"{user_id}:{code}".encode(), hashlib.sha256).hexdigest()


def code_at(secret, step):
    mac = hmac.new(secret, step.to_bytes(8, "big"), hashlib.sha1).digest()
    at = mac[-1] & 15
    return f"{(int.from_bytes(mac[at:at + 4], 'big') & 0x7FFFFFFF) % 1_000_000:06d}"


def is_on(user):
    return TwoStep.objects.filter(user=user, confirmed_at__isnull=False).exists()


def start(user):
    """A new secret that does nothing until a code from it is typed once."""
    secret = secrets.token_bytes(20)
    TwoStep.objects.update_or_create(user=user, defaults={
        "secret": _box().encrypt(secret).decode(), "confirmed_at": None, "last_step": 0, "recovery": []})
    text = base64.b32encode(secret).decode()
    # The name only labels the entry in the app. Cut, so that the address fits in our QR code (106 bytes).
    name = user.username
    while len(quote(name)) > 24:
        name = name[:-1]
    return {"secret": text, "uri": f"otpauth://totp/{quote(f'KrishiOS:{name}')}?" + urlencode({"secret": text, "issuer": "KrishiOS"})}


def _code_ok(row, code, now=None):
    try:
        secret = _box().decrypt(row.secret.encode())
    except InvalidToken:  # SECRET_KEY was changed
        return False
    step = int((now or time.time()) // STEP_S)
    for s in (step - 1, step, step + 1):  # a phone clock can be some seconds off
        # A code read over someone's shoulder must not work a second time.
        if hmac.compare_digest(code_at(secret, s), code) and TwoStep.objects.filter(pk=row.pk, last_step__lt=s).update(last_step=s):
            return True
    return False


def _recovery_ok(row, code):
    with transaction.atomic():
        row = TwoStep.objects.select_for_update().get(pk=row.pk)
        h = _print(row.user_id, code)
        if h not in row.recovery:
            return False
        row.recovery = [x for x in row.recovery if x != h]
        row.save(update_fields=["recovery"])
        return True


def check(user, code):
    """Counted for the person, not the address: whoever gets this far knows the password already."""
    key = f"two-step:{user.pk}"
    cache.add(key, 0, WAIT_S)
    try:
        tries = cache.incr(key)
    except ValueError:
        tries = 1
    if tries > MAX_WRONG:
        raise Throttled(WAIT_S)
    row = TwoStep.objects.filter(user=user).first()
    clean = "".join(c for c in str(code)[:20].upper() if c.isalnum() and c.isascii())
    ok = row is not None and (_code_ok(row, clean) if clean.isdigit() and len(clean) == 6
                              else len(clean) == 8 and row.confirmed_at is not None and _recovery_ok(row, clean))
    if ok:
        cache.delete(key)
    return ok


def confirm(user, code):
    """Switch it on. Returns the recovery codes, which are shown only this once, or None."""
    row = TwoStep.objects.filter(user=user, confirmed_at__isnull=True).first()
    if row is None or not check(user, code):
        return None
    codes = ["".join(secrets.choice(LETTERS) for _ in range(8)) for _ in range(RECOVERY_CODES)]
    TwoStep.objects.filter(pk=row.pk).update(confirmed_at=timezone.now(), recovery=[_print(user.pk, c) for c in codes])
    return [f"{c[:4]}-{c[4:]}" for c in codes]

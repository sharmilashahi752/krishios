"""Alerts on a phone or computer while KrishiOS is closed (Web Push).

The browser gives each device an address at its own push service (Google, Mozilla, Microsoft or
Apple), which is free and needs no account. The text is encrypted for that one device (RFC 8291),
so the push service cannot read it. A phone shows alerts on its lock screen, so they never hold
amounts, names or crops: only what kind of thing needs attention, and on which farm."""
import base64
import hashlib
import hmac
import json
import logging
import os
import time
from urllib.parse import urlsplit

import jwt
import requests
from cryptography.hazmat.primitives import hashes
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives.serialization import Encoding, PublicFormat
from django.conf import settings
from django.db import transaction

from config import background

from .models import PushDevice

log = logging.getLogger(__name__)
# The address comes from the browser, so without this list anyone could make the server call any site.
SERVICES = ("fcm.googleapis.com", "push.services.mozilla.com", "notify.windows.com", "push.apple.com")
KEEP_S = 24 * 3600  # a phone that is off gets it when it comes back within a day
TIMEOUT_S = 8
ORDER = int("FFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551", 16)  # of the P-256 curve

# English and Nepali. The bell inside the app has the whole sentence.
TEXTS = {
    "heavy_rain": ("Heavy rain is coming", "भारी वर्षा आउँदै छ"),
    "cold_night": ("A cold night can hurt your crops", "चिसो रातले बालीलाई असर गर्न सक्छ"),
    "late_blight": ("The weather suits late blight", "मौसम डढुवा रोग लाग्ने खालको छ"),
    "heat": ("Very hot days are coming", "धेरै गर्मी हुने दिन आउँदै छन्"),
    "task_in_rain": ("Rain is expected on the day of a task", "काम गर्ने दिन पानी पर्ने सम्भावना छ"),
    "blight_spreading": ("Late blight may be spreading: check the field today", "डढुवा रोग फैलिन सक्छ: आजै खेत हेर्नुहोस्"),
    "disease_found": ("A leaf photo shows a possible disease", "पातको फोटोमा रोग देखिएको हुन सक्छ"),
    "nearby_disease": ("Farms in your district found a crop disease", "तपाईंको जिल्लाका खेतमा बालीको रोग देखियो"),
    "recheck_photo": ("Time to take a new leaf photo", "पातको नयाँ फोटो खिच्ने समय भयो"),
    "soil_dry": ("The soil in a field is dry", "एउटा खेतको माटो सुक्खा छ"),
    "sensor_silent": ("A soil sensor stopped sending", "एउटा माटो सेन्सरले पठाउन छोड्यो"),
    "harvest_due": ("A crop should be ready to harvest", "बाली टिप्ने बेला भएको हुनुपर्छ"),
    "harvest_wait": ("Wait before you pick a sprayed crop", "औषधि छरेको बाली टिप्न पर्खनुहोस्"),
    "close_cycle": ("A crop season has ended", "एउटा बाली सिजन सकियो"),
    "plan_next": ("It is time to plan the next season", "अर्को सिजनको योजना बनाउने समय भयो"),
    "price_up": ("The price of a crop you have not sold is up", "तपाईंले बेच्न बाँकी बालीको मूल्य बढेको छ"),
    "price_reached": ("A market price reached the level you chose", "बजार मूल्य तपाईंले रोजेको तहमा पुग्यो"),
    "price_below": ("A market price fell to the level you chose", "बजार मूल्य तपाईंले रोजेको तहमा झर्‍यो"),
    "unsold": ("A harvest is not recorded as sold yet", "टिपेको बाली बेचेको भनेर लेखिएको छैन"),
    "low_stock": ("Something in your stock is running low", "भण्डारको कुनै सामान सकिन लागेको छ"),
    "loan_overdue": ("A loan is past its date", "एउटा ऋण तिर्ने मिति नाघ्यो"),
    "loan_due": ("A loan is due soon", "एउटा ऋण तिर्ने मिति नजिकिँदै छ"),
    "order_due": ("An order must be delivered soon", "एउटा अर्डर चाँडै पुर्‍याउनुपर्छ"),
    "order_late": ("An order is late", "एउटा अर्डर ढिलो भयो"),
    "order_short": ("You promised more than you may have", "तपाईंसँग हुने भन्दा बढी अर्डर लिइएको छ"),
    "buyer_owes": ("A buyer has not paid you yet", "एक ग्राहकले अझै पैसा तिरेका छैनन्"),
    "over_budget": ("A crop has cost more than planned", "एउटा बालीमा योजनाभन्दा बढी खर्च भयो"),
    "tasks_overdue": ("Some work on the farm is overdue", "खेतको केही काम ढिला भएको छ"),
    "task_assigned": ("You have a new task", "तपाईंलाई नयाँ काम दिइएको छ"),
    "payment_sent": ("A business sent a payment to check", "एउटा व्यवसायले जाँच्नुपर्ने भुक्तानी पठायो"),
    "payment_approved": ("Your payment was received", "तपाईंको भुक्तानी प्राप्त भयो"),
    "payment_rejected": ("Your payment was not accepted", "तपाईंको भुक्तानी स्वीकृत भएन"),
    "usage_low": ("This month's AI allowance is nearly used up", "यस महिनाको एआई सीमा सकिन लागेको छ"),
    "usage_full": ("This month's AI allowance is used up", "यस महिनाको एआई सीमा सकियो"),
    "plan_ending": ("Your KrishiOS plan ends soon", "तपाईंको KrishiOS प्याकेज सकिन लागेको छ"),
    "plan_ended": ("Your KrishiOS plan has ended", "तपाईंको KrishiOS प्याकेज सकियो"),
    "hello": ("Alerts now reach this device", "अब यो यन्त्रमा सूचना आउँछ"),
}
# Blue messages can wait until the app is opened, except these. Good news (green) always can.
ALSO = {"task_assigned", "payment_sent", "payment_approved", "hello"}


def b64(raw):
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode()


def unb64(text):
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


def point(key):
    return key.public_key().public_bytes(Encoding.X962, PublicFormat.UncompressedPoint)


def server_key():
    """Made from the server's secret, so there is nothing more to set up. Devices notice when it
    changes and sign up again (frontend/src/lib/push.ts)."""
    seed = hmac.new(settings.SECRET_KEY.encode(), b"krishios web push", hashlib.sha512).digest()
    return ec.derive_private_key(int.from_bytes(seed, "big") % (ORDER - 1) + 1, ec.SECP256R1())


def public_key():
    return b64(point(server_key()))


def allowed(endpoint):
    try:
        u = urlsplit(endpoint)
        host, port = u.hostname or "", u.port
    except ValueError:
        return False
    return (u.scheme == "https" and port in (None, 443) and "@" not in u.netloc
            and any(host == s or host.endswith("." + s) for s in SERVICES))


def encrypt(text, p256dh, auth, key=None, salt=None):
    """RFC 8291 with the aes128gcm coding of RFC 8188, in one record."""
    key, salt = key or ec.generate_private_key(ec.SECP256R1()), salt or os.urandom(16)
    theirs = unb64(p256dh)
    shared = key.exchange(ec.ECDH(), ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), theirs))

    def derive(secret, salt, info, length):
        return HKDF(hashes.SHA256(), length, salt, info).derive(secret)

    secret = derive(shared, unb64(auth), b"WebPush: info\0" + theirs + point(key), 32)
    aes = AESGCM(derive(secret, salt, b"Content-Encoding: aes128gcm\0", 16))
    nonce = derive(secret, salt, b"Content-Encoding: nonce\0", 12)
    head = salt + (4096).to_bytes(4, "big") + bytes([len(point(key))]) + point(key)
    return head + aes.encrypt(nonce, text + b"\x02", None)


def send(device, data):
    """True when the push service took it. A device that is gone is forgotten."""
    host = urlsplit(device.endpoint)
    claims = {"aud": f"{host.scheme}://{host.netloc}", "exp": int(time.time()) + 12 * 3600}
    if settings.PUSH_CONTACT:
        claims["sub"] = settings.PUSH_CONTACT
    token = jwt.encode(claims, server_key(), algorithm="ES256")
    try:
        body = encrypt(json.dumps(data, ensure_ascii=False).encode(), device.p256dh, device.auth)
        r = requests.post(device.endpoint, data=body, timeout=TIMEOUT_S, allow_redirects=False, headers={
            "Authorization": f"vapid t={token}, k={public_key()}", "Content-Encoding": "aes128gcm",
            "Content-Type": "application/octet-stream", "TTL": str(KEEP_S), "Urgency": "high"})
    except (requests.RequestException, ValueError) as e:
        log.warning("Push to %s failed: %s", host.hostname, type(e).__name__)
        return False
    if r.status_code in (404, 410):
        device.delete()
    elif not r.ok:
        log.warning("Push to %s refused: %s", host.hostname, r.status_code)
    return r.ok


def message(device, code, link="", farm=None):
    return {"title": TEXTS[code][device.lang == "ne"], "body": farm.name if farm else "KrishiOS", "link": link or "/farms",
            "group": f"farm-{farm.id}" if farm else code, "home": f"/farms/{farm.id}" if farm else link or "/farms"}


def tell(users, code, level, link="", farm=None):
    """Send to every device of these people, once the records are saved."""
    if code not in TEXTS or not (level in ("red", "amber") or code in ALSO):
        return
    ids = [u.id for u in users]

    def run():
        for d in PushDevice.objects.filter(user__in=ids, user__is_active=True):
            send(d, message(d, code, link, farm))

    if ids and PushDevice.objects.filter(user__in=ids).exists():
        transaction.on_commit(lambda: background.start(run) if background.allowed() else run())

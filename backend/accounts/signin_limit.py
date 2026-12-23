"""Slows down guessing of passwords, on the website and on /admin/ alike: after 10 wrong ones
for a username from one address, that pair waits 15 minutes. Other addresses can still sign in
to the account, so nobody can lock a farmer out by typing wrong passwords for them."""
import hashlib

from django.contrib.auth.backends import ModelBackend
from django.core.cache import cache
from django.core.exceptions import PermissionDenied
from rest_framework.throttling import BaseThrottle

MAX_WRONG = 10
WAIT_S = 15 * 60


def _key(request, username):
    pair = f"{BaseThrottle().get_ident(request)}|{str(username).strip().lower()}"
    return "wrong-password:" + hashlib.sha256(pair.encode()).hexdigest()


def blocked(request, username):
    return cache.get(_key(request, username), 0) >= MAX_WRONG


class LimitedBackend(ModelBackend):
    def authenticate(self, request, username=None, password=None, **kwargs):
        if request is None or username is None:  # not a sign-in from outside
            return super().authenticate(request, username=username, password=password, **kwargs)
        key = _key(request, username)
        cache.add(key, 0, WAIT_S)
        try:
            tries = cache.incr(key)  # counted before the check, so many guesses at once do not help
        except ValueError:  # it ran out just now
            tries = 1
        if tries > MAX_WRONG:
            raise PermissionDenied
        user = super().authenticate(request, username=username, password=password, **kwargs)
        if user is not None:
            cache.delete(key)
        return user

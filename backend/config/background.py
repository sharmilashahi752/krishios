"""Fetch something from another website while the page is already shown."""
import logging
import threading

from django.conf import settings
from django.db import connection

log = logging.getLogger(__name__)


def allowed() -> bool:
    return settings.FETCH_IN_BACKGROUND


def start(work, *args):
    def run():
        try:
            work(*args)
        except Exception:  # nobody waits for this thread, so the log is the only place to say it
            log.exception("%s failed", work.__name__)
        finally:
            connection.close()

    threading.Thread(target=run, daemon=True).start()

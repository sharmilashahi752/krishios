"""Copies the text of one photo of a paper (a bill, a soil report) into JSON with Gemini, for one AI question.
The callers check and work out everything else in code. The photo is not kept."""
import json
import logging

from django.conf import settings
from rest_framework.exceptions import ValidationError

from billing import services as billing
from config.exceptions import AIUnavailable
from vision.second_opinion import available, small_jpeg

from . import agent
from .rag import gemini_client

log = logging.getLogger(__name__)
MAX_SIDE = 1600  # small print; a leaf needs less


class NotRead(Exception):
    pass


def read(photo, prompt, schema, tidy, models=None):
    """tidy() turns the model's JSON into what the form shows; if it cannot, the photo was not read."""
    from google.genai import types

    config = types.GenerateContentConfig(
        system_instruction=prompt, temperature=0, response_mime_type="application/json", response_schema=schema,
        http_options=types.HttpOptions(timeout=agent.GEMINI_TIMEOUT_MS))
    models = models or [m for m in (settings.GEMINI_MODEL, settings.GEMINI_FALLBACK_MODEL) if m]
    try:
        part = types.Part.from_bytes(data=small_jpeg(photo, MAX_SIDE), mime_type="image/jpeg")
        reply, _ = agent._generate(gemini_client(), models, [part], config)
        return tidy(json.loads(reply.text))
    except Exception as e:
        raise NotRead(str(e)[:200]) from e


def from_request(request, org, reader):
    """reader(photo bytes) for the photo in this request. Counted as one AI question, given back when it fails."""
    from vision.serializers import PhotoSerializer

    if not available():
        raise ValidationError({"detail": "The AI service is not set up on this server."})
    s = PhotoSerializer(data=request.data)
    s.is_valid(raise_exception=True)
    photo = s.validated_data["image"]
    photo.seek(0)
    if not billing.consume(org, "ai_questions"):
        raise billing.LimitReached("ai_questions", billing.tier_of(org).ai_questions)
    try:
        return reader(photo.read())
    except Exception as e:
        billing.refund(org, "ai_questions")
        if isinstance(e, NotRead):
            log.warning("A photo could not be read: %s", e)
            raise AIUnavailable from e
        raise

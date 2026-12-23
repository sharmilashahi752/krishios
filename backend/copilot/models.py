from django.conf import settings
from django.db import models, transaction
from django.db.models.signals import post_delete
from django.dispatch import receiver

from accounts.models import Organization
from farms.models import Farm

from .fields import EmbeddingField

EMBED_DIM = 768


class KnowledgeDocument(models.Model):
    """A guide, manual or note the assistant can quote.

    organization = None means shared with every farm (managed by platform
    admins). Otherwise it is private to that organization."""

    class Status(models.TextChoices):
        READY = "ready", "Ready"
        FAILED = "failed", "Failed"
        PROCESSING = "processing", "Processing"

    organization = models.ForeignKey(Organization, null=True, blank=True, on_delete=models.CASCADE, related_name="documents")
    title = models.CharField(max_length=200)
    source = models.CharField(max_length=255, blank=True, help_text="Publisher, author, year or URL, shown in citations")
    file = models.FileField(upload_to="knowledge/%Y/", null=True, blank=True)
    status = models.CharField(max_length=12, choices=Status.choices, default=Status.PROCESSING)
    error = models.CharField(max_length=255, blank=True)
    chunk_count = models.PositiveIntegerField(default=0)
    embedded = models.BooleanField(default=False, help_text="Chunks have vector embeddings")
    uploaded_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="+")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return self.title


class DocumentChunk(models.Model):
    document = models.ForeignKey(KnowledgeDocument, on_delete=models.CASCADE, related_name="chunks")
    index = models.PositiveIntegerField()
    page = models.PositiveIntegerField(null=True, blank=True)
    text = models.TextField()
    embedding = EmbeddingField(dimensions=EMBED_DIM)

    class Meta:
        ordering = ["document", "index"]


class Conversation(models.Model):
    """A chat with the assistant about one farm. Only its author can read it."""

    farm = models.ForeignKey(Farm, on_delete=models.CASCADE, related_name="conversations")
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="conversations")
    title = models.CharField(max_length=120, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["-updated_at"]


class Message(models.Model):
    class Role(models.TextChoices):
        USER = "user", "User"
        ASSISTANT = "assistant", "Assistant"

    conversation = models.ForeignKey(Conversation, on_delete=models.CASCADE, related_name="messages")
    role = models.CharField(max_length=10, choices=Role.choices)
    content = models.TextField()
    citations = models.JSONField(default=list, blank=True)
    tool_calls = models.JSONField(default=list, blank=True, help_text="Farm data the assistant looked up")
    actions = models.JSONField(default=list, blank=True, help_text="Changes proposed by the assistant, waiting for confirmation")
    mode = models.CharField(max_length=20, blank=True, help_text="gemini or offline")
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at", "id"]


@receiver(post_delete, sender=KnowledgeDocument)
def delete_file(instance, **kwargs):
    """Also runs when the whole farm or business is deleted, so no private file stays behind."""
    if instance.file:
        transaction.on_commit(lambda: instance.file.storage.delete(instance.file.name))

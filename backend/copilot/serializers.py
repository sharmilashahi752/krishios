from rest_framework import serializers

from accounts.models import Organization
from diary.serializers import FarmField
from farms.serializers import OrgOwnedPrimaryKeyField

from .models import Conversation, KnowledgeDocument, Message


class KnowledgeDocumentSerializer(serializers.ModelSerializer):
    organization = OrgOwnedPrimaryKeyField(queryset=Organization.objects.all(), org_lookup="id", required=False, allow_null=True)
    shared = serializers.SerializerMethodField()
    uploaded_by_name = serializers.SerializerMethodField()
    file = serializers.FileField(write_only=True, required=False)
    text = serializers.CharField(write_only=True, required=False, allow_blank=True)

    class Meta:
        model = KnowledgeDocument
        fields = ["id", "organization", "title", "source", "file", "text", "status", "error", "chunk_count", "embedded",
                  "shared", "uploaded_by_name", "created_at"]
        read_only_fields = ["status", "error", "chunk_count", "embedded"]

    def get_shared(self, o):
        return o.organization_id is None

    def get_uploaded_by_name(self, o):
        return (o.uploaded_by.first_name or o.uploaded_by.username) if o.uploaded_by else None

    def validate(self, attrs):
        if self.instance is None and not attrs.get("file") and not attrs.get("text"):
            raise serializers.ValidationError("Upload a PDF/text file or paste the text.")
        f = attrs.get("file")
        if f and not f.name.lower().endswith((".pdf", ".txt", ".md")):
            raise serializers.ValidationError({"file": "Use a PDF, .txt or .md file."})
        if f and f.size > 20 * 1024 * 1024:
            raise serializers.ValidationError({"file": "File must be smaller than 20 MB."})
        return attrs


class MessageSerializer(serializers.ModelSerializer):
    class Meta:
        model = Message
        fields = ["id", "role", "content", "citations", "tool_calls", "actions", "mode", "created_at"]


class ConversationSerializer(serializers.ModelSerializer):
    farm = FarmField()

    class Meta:
        model = Conversation
        fields = ["id", "farm", "title", "created_at", "updated_at"]
        read_only_fields = ["title"]


class ConversationDetailSerializer(ConversationSerializer):
    messages = MessageSerializer(many=True, read_only=True)

    class Meta(ConversationSerializer.Meta):
        fields = ConversationSerializer.Meta.fields + ["messages"]

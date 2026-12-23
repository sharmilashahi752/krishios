from django.conf import settings
from django.db import connection, transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404
from rest_framework import mixins, viewsets
from rest_framework.decorators import action, api_view
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.response import Response

from accounts.permissions import EDITORS, audit, org_ids_for, require_role, role_in
from billing.services import check_room
from config.throttles import AIThrottle
from diary.models import CropCycle
from diary.serializers import ExpenseSerializer, TaskSerializer
from farms.models import Farm

from . import agent, rag
from .fields import pgvector_enabled
from .models import Conversation, KnowledgeDocument
from .serializers import ConversationDetailSerializer, ConversationSerializer, KnowledgeDocumentSerializer, MessageSerializer


class KnowledgeDocumentViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.CreateModelMixin,
                               mixins.DestroyModelMixin, viewsets.GenericViewSet):
    """Shared documents (organization empty) are managed by platform admins;
    owners/managers can add private documents for their organization."""

    serializer_class = KnowledgeDocumentSerializer
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def get_queryset(self):
        qs = KnowledgeDocument.objects.select_related("uploaded_by")
        qs = qs.filter(Q(organization__isnull=True) | Q(organization_id__in=org_ids_for(self.request.user)))
        # Someone in two businesses sees one business's documents at a time.
        org = self.request.query_params.get("organization", "")
        if org:
            qs = qs.filter(Q(organization__isnull=True) | Q(organization_id=int(org) if org.isdecimal() else 0))
        scope = self.request.query_params.get("scope")
        if scope == "shared":
            qs = qs.filter(organization__isnull=True)
        elif scope == "mine":
            qs = qs.filter(organization__isnull=False)
        return qs

    def _check_write(self, org_id):
        if org_id is None:
            if not self.request.user.is_staff:
                raise PermissionDenied("Only platform admins can manage shared documents.")
        else:
            require_role(self.request.user, org_id, EDITORS)

    @transaction.atomic
    def perform_create(self, serializer):
        org = serializer.validated_data.get("organization")
        self._check_write(org.id if org else None)
        upload = serializer.validated_data.pop("file", None)
        text = serializer.validated_data.pop("text", "")
        if org:
            check_room(org.id, "max_documents")
        doc = serializer.save(uploaded_by=self.request.user)
        if upload:
            data = upload.read()
            upload.seek(0)
            doc.file.save(upload.name, upload, save=True)
            rag.ingest(doc, data, upload.name)
        else:
            rag.ingest(doc, text.encode("utf-8"), "pasted.txt")
        if org:
            audit(self.request.user, org.id, "create", doc, f"Knowledge document '{doc.title}'")

    @transaction.atomic
    def perform_destroy(self, instance):
        self._check_write(instance.organization_id)
        if instance.organization_id:
            audit(self.request.user, instance.organization_id, "delete", instance, f"Knowledge document '{instance.title}'")
        instance.delete()

    @action(detail=True, methods=["get"])
    def chunks(self, request, pk=None):
        doc = self.get_object()
        return Response([{"index": c.index, "page": c.page, "text": c.text} for c in doc.chunks.all()[:200]])

    @action(detail=True, methods=["post"])
    def reindex(self, request, pk=None):
        """Rebuild embeddings (e.g. after adding GEMINI_API_KEY)."""
        doc = self.get_object()
        self._check_write(doc.organization_id)
        text = "\n\n".join(c.text for c in doc.chunks.all()) if not doc.file else None
        if doc.file:
            with doc.file.open("rb") as f:
                rag.ingest(doc, f.read(), doc.file.name)
        else:
            rag.ingest(doc, text.encode("utf-8"), "pasted.txt")
        return Response(KnowledgeDocumentSerializer(doc).data)


class ConversationViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.CreateModelMixin,
                          mixins.DestroyModelMixin, viewsets.GenericViewSet):
    """Chats are private to the person who started them."""

    filterset_fields = ["farm"]

    def get_queryset(self):
        return Conversation.objects.filter(user=self.request.user, farm__organization_id__in=org_ids_for(self.request.user))

    def get_serializer_class(self):
        return ConversationDetailSerializer if self.action == "retrieve" else ConversationSerializer

    def perform_create(self, serializer):
        serializer.save(user=self.request.user)

    @action(detail=True, methods=["post"], throttle_classes=[AIThrottle])
    def ask(self, request, pk=None):
        conv = self.get_object()
        text = (request.data.get("message") or "").strip()
        if not text:
            raise ValidationError({"message": "Type a question."})
        if len(text) > 2000:
            raise ValidationError({"message": "Please keep questions under 2000 characters."})
        role = role_in(request.user, conv.farm.organization_id)
        if role is None:
            raise PermissionDenied("You are no longer a member of this farm.")
        msg = agent.reply(conv, request.user, role, text)
        return Response(MessageSerializer(msg).data)

    @action(detail=True, methods=["post"], url_path=r"actions/(?P<message_id>\d+)/(?P<action_id>\d+)")
    def resolve_action(self, request, pk=None, message_id=None, action_id=None):
        """Confirm or reject a change the assistant proposed. Body: {"decision": "confirm"|"reject"}."""
        conv = self.get_object()
        msg = get_object_or_404(conv.messages, id=message_id)
        act = next((a for a in msg.actions if str(a["id"]) == str(action_id)), None)
        if not act or act["status"] != "pending":
            raise ValidationError("This proposal was already handled.")
        if request.data.get("decision") == "confirm":
            farm = conv.farm
            require_role(request.user, farm.organization_id, EDITORS)
            d = act["data"]
            cycle = None
            if d.get("crop"):
                cycle = CropCycle.objects.filter(farm=farm, crop__name__iexact=d["crop"]).exclude(status="closed").first()
            # The same checks as the Tasks and Expenses pages: the model can propose a bad date or amount.
            data = {"farm": farm.id, "cycle": cycle.id if cycle else None}
            if act["type"] == "task":
                s = TaskSerializer(data={**data, "title": d["title"], "due_date": d.get("due_date")},
                                   context={"request": request})
            else:
                s = ExpenseSerializer(data={**data, "date": d["date"], "category": d["category"],
                                            "description": d.get("description", ""),
                                            "amount_npr": f"{float(d['amount_npr']):.2f}"}, context={"request": request})
            s.is_valid(raise_exception=True)
            with transaction.atomic():
                obj = s.save() if act["type"] == "task" else s.save(recorded_by=request.user)
                audit(request.user, farm.organization_id, "create", obj, f"From Copilot: {act['summary']}")
            act["status"], act["object_id"] = "confirmed", obj.id
        else:
            act["status"] = "rejected"
        msg.save(update_fields=["actions"])
        return Response(MessageSerializer(msg).data)


@api_view(["GET"])
def copilot_status(request):
    """?farm=<id> counts only the documents Copilot can read for that farm."""
    orgs = org_ids_for(request.user)
    farm_id = request.query_params.get("farm", "")
    if farm_id:
        farm = get_object_or_404(Farm, id=farm_id if farm_id.isdecimal() else 0, organization_id__in=orgs)
        orgs = [farm.organization_id]
    return Response({
        "gemini": bool(settings.GEMINI_API_KEY),
        "model": settings.GEMINI_MODEL if settings.GEMINI_API_KEY else None,
        "embedding_model": settings.GEMINI_EMBED_MODEL if settings.GEMINI_API_KEY else None,
        "vector_store": "pgvector" if pgvector_enabled(connection) else "numpy (development)",
        "documents": KnowledgeDocument.objects.filter(
            Q(organization__isnull=True) | Q(organization_id__in=orgs), status="ready").count(),
    })


@api_view(["GET"])
def knowledge_search(request):
    farm_id = request.query_params.get("farm", "")
    farm = get_object_or_404(Farm, id=farm_id if farm_id.isdecimal() else 0, organization_id__in=org_ids_for(request.user))
    return Response(rag.search(request.query_params.get("q", ""), farm.organization_id, k=8))

from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Count
from rest_framework import generics, mixins, status, viewsets
from rest_framework.decorators import action, api_view
from rest_framework.exceptions import PermissionDenied
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.tokens import RefreshToken

from .models import AuditLog, Membership, Organization
from .permissions import EDITORS, OWNER, audit, org_ids_for, require_role
from .serializers import (
    AddMemberSerializer,
    AuditLogSerializer,
    MembershipSerializer,
    OrganizationSerializer,
    RegisterSerializer,
    UserSerializer,
)

User = get_user_model()


class RegisterView(APIView):
    permission_classes = [AllowAny]

    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        refresh = RefreshToken.for_user(user)
        return Response(
            {"user": UserSerializer(user).data, "access": str(refresh.access_token), "refresh": str(refresh)},
            status=status.HTTP_201_CREATED,
        )


class MeView(generics.RetrieveAPIView):
    serializer_class = UserSerializer

    def get_object(self):
        return self.request.user

    def retrieve(self, request, *args, **kwargs):
        data = UserSerializer(request.user).data
        data["memberships"] = MembershipSerializer(
            request.user.memberships.select_related("organization"), many=True
        ).data
        return Response(data)


class OrganizationViewSet(
    mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.CreateModelMixin,
    mixins.UpdateModelMixin, viewsets.GenericViewSet,
):
    serializer_class = OrganizationSerializer

    def get_queryset(self):
        return Organization.objects.filter(id__in=org_ids_for(self.request.user)).order_by("name")

    @transaction.atomic
    def perform_create(self, serializer):
        org = serializer.save()
        Membership.objects.create(user=self.request.user, organization=org, role=OWNER)

    def perform_update(self, serializer):
        require_role(self.request.user, serializer.instance.id, {OWNER})
        serializer.save()

    @action(detail=True, methods=["get", "post"])
    def members(self, request, pk=None):
        org = self.get_object()
        if request.method == "GET":
            require_role(request.user, org.id, EDITORS)
            qs = org.memberships.select_related("user", "organization").order_by("role", "user__username")
            return Response(MembershipSerializer(qs, many=True).data)

        require_role(request.user, org.id, {OWNER})
        s = AddMemberSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        user, created = User.objects.get_or_create(
            username=s.validated_data["username"],
            defaults={"first_name": s.validated_data.get("first_name", "")},
        )
        if created:
            user.set_password(s.validated_data["password"])
            user.save()
        membership, _ = Membership.objects.update_or_create(
            user=user, organization=org, defaults={"role": s.validated_data["role"]}
        )
        audit(request.user, org.id, "create", membership, f"Added {user.username} as {membership.role}")
        return Response(MembershipSerializer(membership).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["patch", "delete"], url_path=r"members/(?P<member_id>\d+)")
    def member_detail(self, request, pk=None, member_id=None):
        org = self.get_object()
        require_role(request.user, org.id, {OWNER})
        membership = generics.get_object_or_404(Membership, id=member_id, organization=org)
        if membership.user_id == request.user.id:
            return Response({"detail": "You cannot change your own membership."}, status=400)
        if request.method == "DELETE":
            audit(request.user, org.id, "delete", membership, f"Removed {membership.user.username}")
            membership.delete()
            return Response(status=status.HTTP_204_NO_CONTENT)
        role = request.data.get("role")
        if role not in Membership.Role.values:
            return Response({"role": "Invalid role."}, status=400)
        membership.role = role
        membership.save()
        audit(request.user, org.id, "update", membership, f"{membership.user.username} is now {role}")
        return Response(MembershipSerializer(membership).data)

    @action(detail=True, methods=["get"], url_path="audit-log")
    def audit_log(self, request, pk=None):
        org = self.get_object()
        require_role(request.user, org.id, EDITORS)
        qs = AuditLog.objects.filter(organization=org).select_related("user")[:200]
        return Response(AuditLogSerializer(qs, many=True).data)


@api_view(["GET"])
def platform_stats(request):
    """Super admin overview of the whole platform (no private farm records)."""
    if not request.user.is_staff:
        raise PermissionDenied("Platform admins only.")
    from copilot.models import Conversation, KnowledgeDocument
    from crops.models import Crop
    from farms.models import Farm
    from vision.models import Disease, Inspection

    orgs = Organization.objects.annotate(members=Count("memberships", distinct=True), farm_count=Count("farms", distinct=True))
    return Response({
        "organizations": Organization.objects.count(),
        "users": User.objects.count(),
        "farms": Farm.objects.count(),
        "crops": Crop.objects.count(),
        "crops_unreviewed": Crop.objects.filter(reviewed=False).count(),
        "diseases": Disease.objects.count(),
        "inspections": Inspection.objects.count(),
        "inspections_uncertain": Inspection.objects.filter(status="uncertain").count(),
        "inspections_wrong": Inspection.objects.filter(feedback="wrong").count(),
        "shared_documents": KnowledgeDocument.objects.filter(organization__isnull=True).count(),
        "private_documents": KnowledgeDocument.objects.filter(organization__isnull=False).count(),
        "conversations": Conversation.objects.count(),
        "tenants": [{"id": o.id, "name": o.name, "members": o.members, "farms": o.farm_count, "created_at": o.created_at}
                    for o in orgs.order_by("-created_at")[:50]],
    })

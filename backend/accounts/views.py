from django.contrib.auth import get_user_model
from django.db import transaction
from django.db.models import Count
from django.http import FileResponse
from django.utils import timezone
from rest_framework import generics, mixins, status, viewsets
from rest_framework.decorators import action, api_view
from rest_framework.exceptions import PermissionDenied, Throttled, ValidationError
from rest_framework.permissions import AllowAny
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import InvalidToken, TokenError
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.views import TokenObtainPairView

from billing import services as billing
from config.throttles import LoginThrottle, SignUpThrottle

from .models import AuditLog, FirstPassword, Invitation, Membership, Organization, TwoStep
from . import export, password_reset, session, signin_limit, two_step
from .permissions import EDITORS, OWNER, audit, org_ids_for, require_role
from .serializers import (
    AddMemberSerializer,
    AuditLogSerializer,
    ChangePasswordSerializer,
    InvitationSerializer,
    MembershipSerializer,
    OrganizationSerializer,
    RegisterSerializer,
    ResetPasswordSerializer,
    UserSerializer,
)

User = get_user_model()


class LoginView(TokenObtainPairView):
    throttle_classes = [LoginThrottle]

    def post(self, request, *args, **kwargs):
        session.check_origin(request)
        if signin_limit.blocked(request, request.data.get("username", "")):
            raise Throttled(signin_limit.WAIT_S)
        s = self.get_serializer(data=request.data)
        try:
            s.is_valid(raise_exception=True)
        except TokenError as e:
            raise InvalidToken(e.args[0]) from e
        if two_step.is_on(s.user):
            code = str(request.data.get("code") or "")
            if not code:  # the password is right: the page now asks for the code
                return Response({"two_step": True})
            if not two_step.check(s.user, code):
                raise ValidationError({"code": "The code is not right. Wait for the next one on your phone."})
        return session.set_cookie(Response({"access": s.validated_data["access"]}), s.validated_data["refresh"])


class TwoStepView(APIView):
    """GET: is it on? POST {password}: a new secret. PUT {code}: switch on. DELETE {password, code}: switch off."""

    throttle_classes = [LoginThrottle]

    def get_throttles(self):
        return [] if self.request.method == "GET" else super().get_throttles()

    def _password(self, request):
        if not request.user.check_password(str(request.data.get("password", ""))):
            raise ValidationError({"password": "This is not your current password."})

    def get(self, request):
        row = TwoStep.objects.filter(user=request.user, confirmed_at__isnull=False).first()
        return Response({"on": row is not None, "recovery_left": len(row.recovery) if row else 0})

    def post(self, request):
        self._password(request)
        if two_step.is_on(request.user):
            raise ValidationError({"detail": "Two-step sign-in is already on."})
        return Response(two_step.start(request.user))

    def put(self, request):
        codes = two_step.confirm(request.user, request.data.get("code", ""))
        if codes is None:
            raise ValidationError({"code": "The code is not right. Wait for the next one on your phone."})
        return Response({"recovery_codes": codes})

    def delete(self, request):
        self._password(request)
        if two_step.is_on(request.user) and not two_step.check(request.user, request.data.get("code", "")):
            raise ValidationError({"code": "The code is not right. Wait for the next one on your phone."})
        TwoStep.objects.filter(user=request.user).delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class RefreshView(APIView):
    """A new access key for a browser that holds the sign-in cookie."""

    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        session.check_origin(request)
        s = TokenRefreshSerializer(data={"refresh": request.COOKIES.get(session.COOKIE, "")})
        try:
            s.is_valid(raise_exception=True)
        except (TokenError, ValidationError, User.DoesNotExist):
            return Response({"detail": "Sign in again."}, status=status.HTTP_401_UNAUTHORIZED)
        return Response({"access": s.validated_data["access"]})


class LogoutView(APIView):
    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        session.check_origin(request)
        return session.end(request, Response(status=status.HTTP_204_NO_CONTENT))


class RegisterView(APIView):
    throttle_classes = [SignUpThrottle]
    permission_classes = [AllowAny]
    authentication_classes = []  # an old, expired login must not block signing up

    def post(self, request):
        session.check_origin(request)
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        return session.signed_in(user, status.HTTP_201_CREATED, user=UserSerializer(user).data)


class MeView(generics.RetrieveDestroyAPIView):
    serializer_class = UserSerializer

    @transaction.atomic
    def destroy(self, request, *args, **kwargs):
        """Delete your own account. What you recorded stays with the business, without your name."""
        user = request.user
        if not user.check_password(str(request.data.get("password", ""))):
            raise ValidationError({"password": "This is not your current password."})
        if user.is_staff:
            raise ValidationError({"detail": "A platform admin's account cannot be deleted here."})
        mine = list(user.memberships.select_related("organization"))
        list(Organization.objects.select_for_update().filter(id__in=[m.organization_id for m in mine]).order_by("id"))  # locks them
        for m in mine:
            if m.role == OWNER and not m.organization.memberships.filter(role=OWNER).exclude(user=user).exists():
                raise ValidationError({"detail": "You are the only owner of a farm business. Delete the business or make someone else an owner first."})
            end_membership(m)
        user.delete()
        return session.end(request, Response(status=status.HTTP_204_NO_CONTENT))

    def get_object(self):
        return self.request.user

    def retrieve(self, request, *args, **kwargs):
        data = UserSerializer(request.user).data
        data["memberships"] = MembershipSerializer(
            request.user.memberships.select_related("organization"), many=True
        ).data
        # True while the password is still the one a farm owner chose for them.
        data["needs_own_password"] = FirstPassword.objects.filter(user=request.user).exists()
        return Response(data)


class ChangePasswordView(APIView):
    """Change your own password. Every other device is signed out."""

    def post(self, request):
        s = ChangePasswordSerializer(data=request.data, context={"request": request})
        s.is_valid(raise_exception=True)
        password_reset.set_password(request.user, s.validated_data["new_password"])
        return session.signed_in(request.user)


class ResetPasswordView(APIView):
    """Choose a new password with a one-time code from the farm owner or a platform admin."""

    throttle_classes = [LoginThrottle]

    permission_classes = [AllowAny]
    authentication_classes = []

    def post(self, request):
        session.check_origin(request)
        s = ResetPasswordSerializer(data=request.data)
        s.is_valid(raise_exception=True)
        user = s.validated_data["user"]
        if not password_reset.check_code(user, s.validated_data["code"]):
            # The same answer for a wrong name, a wrong code and an old code.
            raise ValidationError({"detail": "The username or the code is not right, or the code is too old. Ask for a new code."})
        password_reset.set_password(user, s.validated_data["new_password"])
        if two_step.is_on(user):  # whoever holds the reset code may not have the phone
            return Response({"two_step": True})
        return session.signed_in(user)


@api_view(["POST"])
def admin_reset_code(request):
    """Platform admin: a one-time code for anyone who forgot their password."""
    if not request.user.is_staff:
        raise PermissionDenied("Platform admins only.")
    user = User.objects.filter(username__iexact=str(request.data.get("username", "")).strip(), is_active=True).first()
    if user is None:
        raise ValidationError({"username": "Nobody uses this username."})
    if user.is_staff:
        raise ValidationError({"username": "A platform admin's password cannot be reset here."})
    with transaction.atomic():
        data = password_reset.make_code(user)
        for m in user.memberships.all():  # the businesses they can open should know
            audit(request.user, m.organization_id, "update", m, f"Platform admin made a password reset code for {user.username}")
    return Response(data)


@api_view(["POST"])
def admin_two_step_off(request):
    """Platform admin: for someone who lost the phone and the recovery codes. The password stays."""
    if not request.user.is_staff:
        raise PermissionDenied("Platform admins only.")
    user = User.objects.filter(username__iexact=str(request.data.get("username", "")).strip(), is_active=True).first()
    if user is None:
        raise ValidationError({"username": "Nobody uses this username."})
    if user.is_staff and user != request.user:
        raise ValidationError({"username": "This cannot be done for another platform admin."})
    if user == request.user or not two_step.is_on(user):
        raise ValidationError({"username": "Two-step sign-in is not on for this person." if user != request.user
                               else "Switch off your own two-step sign-in under My account."})
    with transaction.atomic():
        TwoStep.objects.filter(user=user).delete()
        for m in user.memberships.all():
            audit(request.user, m.organization_id, "update", m, f"Platform admin switched off two-step sign-in for {user.username}")
    return Response({"username": user.username})


def end_membership(membership):
    """Take someone out of a business. Work still assigned to them goes back to everyone."""
    from diary.models import Task

    Task.objects.filter(farm__organization_id=membership.organization_id, assigned_to_id=membership.user_id).exclude(
        status=Task.Status.DONE).update(assigned_to=None)
    membership.delete()


class InvitationViewSet(mixins.ListModelMixin, viewsets.GenericViewSet):
    """Invitations sent to the signed-in person. Nobody else can see or answer them."""

    serializer_class = InvitationSerializer

    def get_queryset(self):
        return Invitation.objects.filter(user=self.request.user).select_related("organization", "user", "invited_by")

    @action(detail=True, methods=["post"])
    @transaction.atomic
    def accept(self, request, pk=None):
        inv = self.get_object()
        if FirstPassword.objects.filter(user=request.user).exists():
            # The owner who chose this password could sign in and see the other business.
            raise ValidationError({"detail": "Choose your own password first. Your farm owner knows the current one."})
        membership, _ = Membership.objects.get_or_create(
            user=request.user, organization=inv.organization, defaults={"role": inv.role})
        audit(request.user, inv.organization_id, "create", membership, f"{request.user.username} joined as {membership.role}")
        inv.delete()
        return Response(MembershipSerializer(membership).data)

    @action(detail=True, methods=["post"])
    @transaction.atomic
    def decline(self, request, pk=None):
        inv = self.get_object()
        audit(request.user, inv.organization_id, "delete", inv, f"{request.user.username} declined the invitation")
        inv.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)


class OrganizationViewSet(
    mixins.ListModelMixin, mixins.RetrieveModelMixin, mixins.CreateModelMixin,
    mixins.UpdateModelMixin, viewsets.GenericViewSet,
):
    serializer_class = OrganizationSerializer

    def get_queryset(self):
        return Organization.objects.filter(id__in=org_ids_for(self.request.user)).order_by("name")

    def locked(self):
        """The business, locked so that two owners leaving at once cannot leave it without one."""
        return Organization.objects.select_for_update().get(pk=self.get_object().pk)

    @transaction.atomic
    def perform_create(self, serializer):
        # The free trial comes once, with sign-up; another business starts on the free plan.
        User.objects.select_for_update().get(pk=self.request.user.pk)
        mine = Membership.objects.filter(user=self.request.user, role=OWNER).values_list("organization_id", flat=True)
        if sum(billing.tier_of(o).code == billing.FREE for o in mine) >= billing.MAX_FREE_BUSINESSES:
            raise ValidationError({"detail": f"You already own {billing.MAX_FREE_BUSINESSES} businesses on the Free plan. "
                                             "Upgrade one of them to open another."})
        org = serializer.save()
        Membership.objects.create(user=self.request.user, organization=org, role=OWNER)
        audit(self.request.user, org.id, "create", org, org.name)

    def perform_update(self, serializer):
        require_role(self.request.user, serializer.instance.id, {OWNER})
        old, shared = serializer.instance.name, serializer.instance.share_diseases
        org = serializer.save()
        if org.name != old:
            audit(self.request.user, org.id, "update", org, f"Renamed from {old} to {org.name}")
        if org.share_diseases != shared:
            audit(self.request.user, org.id, "update", org,
                  "Joined the disease warnings of the district" if org.share_diseases else "Left the disease warnings of the district")

    @transaction.atomic
    def destroy(self, request, pk=None):
        """Delete the business with every farm, record, photo and document in it."""
        org = self.locked()
        require_role(request.user, org.id, {OWNER})
        if str(request.data.get("name", "")).strip() != org.name:
            raise ValidationError({"name": "Type the exact name of the business."})
        if org.payments.filter(status="pending").exists():
            raise ValidationError({"detail": "A payment is waiting to be checked. Cancel it first, or wait for the answer."})
        org.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=True, methods=["get"])
    def export(self, request, pk=None):
        org = self.get_object()
        require_role(request.user, org.id, {OWNER})
        audit(request.user, org.id, "export", org, "Downloaded all records")
        return FileResponse(export.build(org), as_attachment=True, filename=f"krishios-{timezone.localdate()}.zip",
                            content_type="application/zip")

    @action(detail=True, methods=["get", "post"])
    def members(self, request, pk=None):
        org = self.get_object()
        if request.method == "GET":
            require_role(request.user, org.id, EDITORS)
            qs = org.memberships.select_related("user", "organization").order_by("role", "user__username")
            return Response(MembershipSerializer(qs, many=True).data)

        require_role(request.user, org.id, {OWNER})
        s = AddMemberSerializer(data=request.data, context={"organization": org})
        s.is_valid(raise_exception=True)
        d = s.validated_data
        with transaction.atomic():
            billing.check_room(org.id, "max_members")
            if d["user"]:  # they have their own account, so joining is their decision
                inv = Invitation.objects.create(user=d["user"], organization=org, role=d["role"], invited_by=request.user)
                audit(request.user, org.id, "create", inv, f"Invited {d['user'].username} as {inv.role}")
                return Response({"invited": True, **InvitationSerializer(inv).data}, status=status.HTTP_201_CREATED)
            user = User.objects.create_user(
                username=d["username"], password=d["password"], first_name=d.get("first_name", ""))
            FirstPassword.objects.create(user=user)
            membership = Membership.objects.create(user=user, organization=org, role=d["role"])
            audit(request.user, org.id, "create", membership, f"Added {user.username} as {membership.role}")
        return Response({"invited": False, **MembershipSerializer(membership).data}, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"], url_path=r"members/(?P<member_id>\d+)/reset-code")
    @transaction.atomic
    def reset_code(self, request, pk=None, member_id=None):
        org = self.get_object()
        require_role(request.user, org.id, {OWNER})
        membership = generics.get_object_or_404(Membership.objects.select_related("user"), id=member_id, organization=org)
        if not password_reset.owner_may_reset(membership):
            raise PermissionDenied("Only a platform admin can reset this person's password.")
        audit(request.user, org.id, "update", membership, f"Made a password reset code for {membership.user.username}")
        return Response(password_reset.make_code(membership.user))

    @action(detail=True, methods=["get"])
    def invitations(self, request, pk=None):
        """People this business invited who have not answered yet."""
        org = self.get_object()
        require_role(request.user, org.id, EDITORS)
        return Response(InvitationSerializer(org.invitations.select_related("user", "organization", "invited_by"), many=True).data)

    @action(detail=True, methods=["delete"], url_path=r"invitations/(?P<invitation_id>\d+)")
    @transaction.atomic
    def invitation_detail(self, request, pk=None, invitation_id=None):
        org = self.get_object()
        require_role(request.user, org.id, {OWNER})
        inv = generics.get_object_or_404(Invitation, id=invitation_id, organization=org)
        audit(request.user, org.id, "delete", inv, f"Cancelled the invitation for {inv.user.username}")
        inv.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=True, methods=["post"])
    @transaction.atomic
    def leave(self, request, pk=None):
        org = self.locked()
        membership = org.memberships.get(user=request.user)
        if membership.role == OWNER and not org.memberships.filter(role=OWNER).exclude(user=request.user).exists():
            raise ValidationError({"detail": "You are the only owner. Make someone else an owner first."})
        audit(request.user, org.id, "delete", membership, f"{request.user.username} left")
        end_membership(membership)
        return Response(status=status.HTTP_204_NO_CONTENT)

    @action(detail=True, methods=["patch", "delete"], url_path=r"members/(?P<member_id>\d+)")
    @transaction.atomic
    def member_detail(self, request, pk=None, member_id=None):
        org = self.locked()
        require_role(request.user, org.id, {OWNER})
        membership = generics.get_object_or_404(Membership, id=member_id, organization=org)
        if membership.user_id == request.user.id:
            return Response({"detail": "You cannot change your own membership."}, status=400)
        if request.method == "DELETE":
            audit(request.user, org.id, "delete", membership, f"Removed {membership.user.username}")
            end_membership(membership)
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

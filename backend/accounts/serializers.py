from django.contrib.auth import get_user_model
from django.contrib.auth.validators import UnicodeUsernameValidator
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import transaction
from rest_framework import serializers

from billing.services import start_trial

from .models import AuditLog, Invitation, Membership, Organization

User = get_user_model()


class UserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["id", "username", "first_name", "last_name", "email", "is_staff"]
        read_only_fields = ["id", "is_staff"]


class RegisterSerializer(serializers.Serializer):
    """Creates a user and their own organization, with the user as owner."""

    username = serializers.CharField(max_length=150, validators=[UnicodeUsernameValidator()])
    password = serializers.CharField(write_only=True)
    email = serializers.EmailField(required=False, allow_blank=True)
    first_name = serializers.CharField(required=False, allow_blank=True, max_length=150)
    organization_name = serializers.CharField(max_length=150)

    def validate_username(self, value):
        if User.objects.filter(username__iexact=value).exists():
            raise serializers.ValidationError("This username is taken.")
        return value

    def validate(self, attrs):
        validate_password(attrs["password"], User(username=attrs["username"]))
        return attrs

    @transaction.atomic
    def create(self, data):
        user = User.objects.create_user(
            username=data["username"],
            password=data["password"],
            email=data.get("email", ""),
            first_name=data.get("first_name", ""),
        )
        org = Organization.objects.create(name=data["organization_name"])
        Membership.objects.create(user=user, organization=org, role=Membership.Role.OWNER)
        start_trial(org)
        return user


class MemberUserSerializer(serializers.ModelSerializer):
    """What colleagues in the same business may see about a person."""

    class Meta:
        model = User
        fields = ["id", "username", "first_name", "last_name", "email"]


class MembershipSerializer(serializers.ModelSerializer):
    user = MemberUserSerializer(read_only=True)
    organization_name = serializers.CharField(source="organization.name", read_only=True)

    class Meta:
        model = Membership
        fields = ["id", "user", "organization", "organization_name", "role", "created_at"]
        read_only_fields = ["id", "user", "organization", "created_at"]


class AddMemberSerializer(serializers.Serializer):
    """Owner adds a member. Creates the account if the username is new
    (workers often have no email, so the owner sets a first password).
    Someone who already has an account is invited instead."""

    username = serializers.CharField(max_length=150)
    role = serializers.ChoiceField(choices=Membership.Role.choices)
    password = serializers.CharField(write_only=True, required=False, allow_blank=True)
    first_name = serializers.CharField(required=False, allow_blank=True, max_length=150)

    def validate(self, attrs):
        # "RAM" and "ram" are the same person, as in sign-up.
        name = attrs["username"]
        user = User.objects.filter(username=name).first() or User.objects.filter(username__iexact=name).first()
        if user is None:
            UnicodeUsernameValidator()(name)
            if not attrs.get("password"):
                raise serializers.ValidationError({"password": "Set a password for the new account."})
            validate_password(attrs["password"], User(username=name))
        elif user.memberships.filter(organization=self.context["organization"]).exists():
            raise serializers.ValidationError({"username": "This person is already on the list. Change their role there."})
        elif user.invitations.filter(organization=self.context["organization"]).exists():
            raise serializers.ValidationError({"username": "This person is already invited and has not answered yet."})
        elif attrs.get("password"):
            # The owner meant to make a new account; do not let a stranger with that name in.
            raise serializers.ValidationError({"username": (
                "Someone else already uses this username. Choose another one, "
                "or leave the password empty if you want to invite that person.")})
        attrs["user"] = user
        return attrs


class InvitationSerializer(serializers.ModelSerializer):
    """Shown to both sides. The business sees only the username it typed until the person accepts."""

    username = serializers.CharField(source="user.username", read_only=True)
    organization_name = serializers.CharField(source="organization.name", read_only=True)
    invited_by_name = serializers.SerializerMethodField()

    class Meta:
        model = Invitation
        fields = ["id", "organization", "organization_name", "username", "role", "invited_by_name", "created_at"]
        read_only_fields = fields

    def get_invited_by_name(self, o):
        return (o.invited_by.first_name or o.invited_by.username) if o.invited_by else None


class ResetPasswordSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=150)
    code = serializers.CharField(max_length=20)
    new_password = serializers.CharField(write_only=True)

    def validate(self, attrs):
        name = attrs["username"]
        attrs["user"] = User.objects.filter(username=name).first() or User.objects.filter(username__iexact=name).first()
        try:  # before the code, so a weak password does not use up a try
            validate_password(attrs["new_password"], User(username=name))
        except DjangoValidationError as e:
            raise serializers.ValidationError({"new_password": e.messages})
        return attrs


class ChangePasswordSerializer(serializers.Serializer):
    current_password = serializers.CharField(write_only=True)
    new_password = serializers.CharField(write_only=True)

    def validate_current_password(self, value):
        if not self.context["request"].user.check_password(value):
            raise serializers.ValidationError("This is not your current password.")
        return value

    def validate(self, attrs):
        if attrs["new_password"] == attrs["current_password"]:
            raise serializers.ValidationError({"new_password": "Choose a password different from the current one."})
        try:
            validate_password(attrs["new_password"], self.context["request"].user)
        except DjangoValidationError as e:
            raise serializers.ValidationError({"new_password": e.messages})
        return attrs


class OrganizationSerializer(serializers.ModelSerializer):
    my_role = serializers.SerializerMethodField()
    farms = serializers.IntegerField(source="farms.count", read_only=True)
    members = serializers.IntegerField(source="memberships.count", read_only=True)

    class Meta:
        model = Organization
        fields = ["id", "name", "share_diseases", "created_at", "my_role", "farms", "members"]
        read_only_fields = ["id", "created_at"]

    def get_my_role(self, obj):
        user = self.context["request"].user
        return obj.memberships.filter(user=user).values_list("role", flat=True).first()


class AuditLogSerializer(serializers.ModelSerializer):
    username = serializers.CharField(source="user.username", read_only=True, default=None)

    class Meta:
        model = AuditLog
        fields = ["id", "action", "model", "object_id", "summary", "changes", "username", "created_at"]

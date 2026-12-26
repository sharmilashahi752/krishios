from django.contrib import admin
from rest_framework.exceptions import Throttled

from django import forms
from django.contrib.admin.forms import AdminAuthenticationForm

from . import two_step
from .models import AuditLog, Membership, Organization


class TwoStepAdminForm(AdminAuthenticationForm):
    code = forms.CharField(label="Code from your phone, if two-step sign-in is on", required=False, max_length=20)

    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        if two_step.is_on(user):
            try:
                ok = two_step.check(user, self.cleaned_data.get("code") or "")
            except Throttled:
                ok = False
            if not ok:
                raise forms.ValidationError("The code is not right. Wait for the next one on your phone.")


admin.site.login_form = TwoStepAdminForm
admin.site.login_template = "accounts/admin_login.html"


class MembershipInline(admin.TabularInline):
    model = Membership
    extra = 0


@admin.register(Organization)
class OrganizationAdmin(admin.ModelAdmin):
    list_display = ["name", "created_at"]
    inlines = [MembershipInline]


@admin.register(AuditLog)
class AuditLogAdmin(admin.ModelAdmin):
    list_display = ["created_at", "organization", "user", "action", "model", "summary"]
    list_filter = ["action", "model"]

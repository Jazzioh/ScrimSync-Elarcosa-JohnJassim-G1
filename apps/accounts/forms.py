from django import forms
from django.contrib.auth.forms import UserChangeForm, UserCreationForm
from django.core.exceptions import ValidationError

from .models import User

ALLOWED_AVATAR_EXTENSIONS = ("jpg", "jpeg", "png", "gif", "webp")
MAX_AVATAR_SIZE = 2 * 1024 * 1024  # 2 MB


def validate_avatar(file):
    """Reject non-image uploads and oversized files (ISS-02)."""
    if not file:
        return file
    name = file.name.lower()
    extension = name.rsplit(".", 1)[-1] if "." in name else ""
    if extension not in ALLOWED_AVATAR_EXTENSIONS:
        raise ValidationError(
            "Avatar must be a JPG, PNG, GIF, or WEBP image."
        )
    if file.size > MAX_AVATAR_SIZE:
        raise ValidationError("Avatar must be 2 MB or smaller.")
    return file


class CustomUserCreationForm(UserCreationForm):
    """Registration. Admins cannot be created through public sign-up."""

    ROLE_CHOICES = [
        (User.Role.PLAYER, User.Role.PLAYER.label),
        (User.Role.TEAM_MANAGER, User.Role.TEAM_MANAGER.label),
        (User.Role.ORGANIZER, User.Role.ORGANIZER.label),
    ]

    role = forms.ChoiceField(
        choices=ROLE_CHOICES,
        initial=User.Role.PLAYER,
    )

    class Meta(UserCreationForm.Meta):
        model = User
        fields = ("username", "email", "first_name", "last_name", "role")

    def clean_email(self):
        email = (self.cleaned_data.get("email") or "").strip().lower()
        if User.objects.filter(email__iexact=email).exists():
            raise ValidationError("An account with this email already exists.")
        return email


UserRegistrationForm = CustomUserCreationForm


class UserProfileUpdateForm(forms.ModelForm):
    """Profile edits for the logged-in user. Role and status are not editable here."""

    class Meta:
        model = User
        fields = (
            "first_name",
            "last_name",
            "email",
            "in_game_name",
            "discord_tag",
            "contact_number",
            "avatar",
        )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            if name == "avatar":
                field.widget.attrs["class"] = "form-control"
            else:
                field.widget.attrs["class"] = "form-control"

    def clean_email(self):
        email = (self.cleaned_data.get("email") or "").strip().lower()
        qs = User.objects.filter(email__iexact=email)
        if self.instance and self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise ValidationError("An account with this email already exists.")
        return email

    def clean_avatar(self):
        return validate_avatar(self.cleaned_data.get("avatar"))


class AdminUserManageForm(forms.ModelForm):
    """Admin edit of any account. Includes role and active status."""

    class Meta:
        model = User
        fields = (
            "username",
            "email",
            "first_name",
            "last_name",
            "role",
            "is_active",
            "in_game_name",
            "discord_tag",
            "contact_number",
        )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for name, field in self.fields.items():
            if isinstance(field.widget, forms.CheckboxInput):
                field.widget.attrs["class"] = "form-check-input"
            elif isinstance(field.widget, forms.Select):
                field.widget.attrs["class"] = "form-select"
            else:
                field.widget.attrs["class"] = "form-control"

    def clean_email(self):
        email = (self.cleaned_data.get("email") or "").strip().lower()
        qs = User.objects.filter(email__iexact=email)
        if self.instance and self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise ValidationError("An account with this email already exists.")
        return email
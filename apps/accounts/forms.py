from django import forms
from django.contrib.auth import get_user_model
from django.contrib.auth.forms import AuthenticationForm, UserCreationForm

User = get_user_model()


class CustomUserCreationForm(UserCreationForm):
    class Meta:
        model = User
        fields = [
            f.name
            for f in User._meta.fields
            if f.name
            not in (
                "id",
                "password",
                "last_login",
                "is_superuser",
                "is_staff",
                "is_active",
                "date_joined",
            )
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            existing = field.widget.attrs.get("class", "")
            css_cls = "form-select" if isinstance(field.widget, forms.Select) else "form-control"
            field.widget.attrs["class"] = f"{existing} {css_cls}".strip()


class CustomLoginForm(AuthenticationForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            existing = field.widget.attrs.get("class", "")
            field.widget.attrs["class"] = f"{existing} form-control".strip()


class ProfileUpdateForm(forms.ModelForm):
    class Meta:
        model = User
        fields = [
            f.name
            for f in ("username", "email", "ign", "discord_tag", "contact_number", "avatar")
            if f in [field.name for field in User._meta.fields]
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            existing = field.widget.attrs.get("class", "")
            field.widget.attrs["class"] = f"{existing} form-control".strip()

    # ISS-02 Resolution: Server-side image type & size validation for avatar uploads
    def clean_avatar(self):
        avatar = self.cleaned_data.get("avatar")
        if avatar and hasattr(avatar, "size"):
            max_bytes = 2 * 1024 * 1024  # 2 MB
            if avatar.size > max_bytes:
                raise forms.ValidationError("Avatar image must be 2 MB or smaller.")
            allowed_types = ("image/jpeg", "image/png", "image/webp")
            content_type = getattr(avatar, "content_type", "")
            if content_type and content_type not in allowed_types:
                raise forms.ValidationError("Only JPG, PNG, or WEBP image files are allowed.")
        return avatar
from datetime import datetime, timezone as dt_timezone
from django import forms
from django.db.models import Q
from django.utils import timezone
from .models import Scrimmage, Team, TeamJoinRequest


class TeamForm(forms.ModelForm):
    class Meta:
        model = Team
        fields = [
            f.name
            for f in Team._meta.fields
            if f.editable and f.name not in ("id", "created_at", "updated_at", "manager")
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for field in self.fields.values():
            existing = field.widget.attrs.get("class", "")
            if isinstance(field.widget, forms.CheckboxInput):
                field.widget.attrs["class"] = f"{existing} form-check-input".strip()
            elif isinstance(field.widget, forms.Select):
                field.widget.attrs["class"] = f"{existing} form-select".strip()
            else:
                field.widget.attrs["class"] = f"{existing} form-control".strip()

    def clean_name(self):
        name = (self.cleaned_data.get("name") or "").strip()
        if len(name) < 2:
            raise forms.ValidationError("Squad name must be at least 2 characters long.")
        qs = Team.objects.filter(name__iexact=name)
        if self.instance and self.instance.pk:
            qs = qs.exclude(pk=self.instance.pk)
        if qs.exists():
            raise forms.ValidationError("A squad with this name already exists.")
        return name

    def clean_tag(self):
        tag = (self.cleaned_data.get("tag") or "").strip().upper()
        if len(tag) < 2 or len(tag) > 10:
            raise forms.ValidationError("Squad tag must be between 2 and 10 characters.")
        return tag


class TeamJoinRequestForm(forms.ModelForm):
    class Meta:
        model = TeamJoinRequest
        fields = ["message"] if "message" in [f.name for f in TeamJoinRequest._meta.fields] else []
        widgets = {
            "message": forms.TextInput(
                attrs={
                    "class": "form-control form-control-sm",
                    "placeholder": "Role / rank note (optional)",
                    "maxlength": "150",
                }
            )
        }

    def clean_message(self):
        msg = (self.cleaned_data.get("message") or "").strip()
        if len(msg) > 150:
            raise forms.ValidationError("Join request note must not exceed 150 characters.")
        return msg


def _to_utc_timestamp(dt):
    if isinstance(dt, str):
        dt = datetime.fromisoformat(dt)
    if timezone.is_naive(dt):
        dt = timezone.make_aware(dt, timezone.get_current_timezone())
    return dt.astimezone(dt_timezone.utc).timestamp()


def _has_2hour_conflict(team, target_dt, exclude_pk=None):
    if not team or not target_dt:
        return False

    target_ts = _to_utc_timestamp(target_dt)
    qs = Scrimmage.objects.filter(Q(host_team=team) | Q(opponent_team=team))
    if exclude_pk is not None:
        qs = qs.exclude(pk=exclude_pk)
    qs = qs.exclude(status=Scrimmage.Status.CANCELLED)

    for existing in qs:
        if existing.scheduled_at is None:
            continue
        existing_ts = _to_utc_timestamp(existing.scheduled_at)
        if abs(existing_ts - target_ts) < 7200:
            return True
    return False


class ScrimmageForm(forms.ModelForm):
    class Meta:
        model = Scrimmage
        fields = [
            f.name
            for f in Scrimmage._meta.fields
            if f.editable
            and f.name not in ("id", "created_at", "updated_at", "created_by", "opponent_team", "status")
        ]
        widgets = {
            "scheduled_at": forms.DateTimeInput(
                attrs={"type": "datetime-local", "class": "form-control"},
                format="%Y-%m-%dT%H:%M",
            ),
        }

    def __init__(self, *args, **kwargs):
        user = kwargs.pop("user", None)
        super().__init__(*args, **kwargs)
        if "scheduled_at" in self.fields:
            self.fields["scheduled_at"].input_formats = [
                "%Y-%m-%dT%H:%M",
                "%Y-%m-%d %H:%M:%S",
                "%Y-%m-%d %H:%M",
            ]
            self.fields["scheduled_at"].required = True

        if "host_team" in self.fields:
            self.fields["host_team"].required = True
            privileged_roles = ("ADMIN", "SYSTEM_ADMIN", "ORGANIZER", "TOURNAMENT_ORGANIZER")
            if user is not None and not (
                getattr(user, "is_superuser", False)
                or getattr(user, "role", "") in privileged_roles
            ):
                self.fields["host_team"].queryset = Team.objects.filter(manager=user)

        for field in self.fields.values():
            existing = field.widget.attrs.get("class", "")
            if isinstance(field.widget, forms.CheckboxInput):
                field.widget.attrs["class"] = f"{existing} form-check-input".strip()
            elif "form-control" not in existing and "form-select" not in existing:
                css_cls = "form-select" if isinstance(field.widget, forms.Select) else "form-control"
                field.widget.attrs["class"] = f"{existing} {css_cls}".strip()

    def clean_scheduled_at(self):
        scheduled_at = self.cleaned_data.get("scheduled_at")
        if not scheduled_at:
            raise forms.ValidationError("Please provide a valid date and time.")
        if timezone.is_naive(scheduled_at):
            scheduled_at = timezone.make_aware(scheduled_at, timezone.get_current_timezone())
        if scheduled_at <= timezone.now():
            raise forms.ValidationError("Scrimmage must be scheduled in the future.")
        return scheduled_at

    def clean(self):
        cleaned_data = super().clean()
        host_team = cleaned_data.get("host_team")
        scheduled_at = cleaned_data.get("scheduled_at")

        if host_team and scheduled_at:
            exclude_pk = self.instance.pk if (self.instance and self.instance.pk) else None
            if _has_2hour_conflict(host_team, scheduled_at, exclude_pk=exclude_pk):
                raise forms.ValidationError(
                    f"{host_team.name} already has a scrimmage scheduled within 2 hours of this time."
                )
        return cleaned_data


class ScrimmageAcceptForm(forms.ModelForm):
    class Meta:
        model = Scrimmage
        fields = ["opponent_team"]

    def __init__(self, *args, **kwargs):
        user = kwargs.pop("user", None)
        scrimmage = kwargs.pop("scrimmage", None) or kwargs.get("instance")
        super().__init__(*args, **kwargs)
        self.scrimmage = scrimmage

        qs = Team.objects.none()
        if scrimmage is not None and user is not None:
            qs = Team.objects.filter(
                manager=user,
                game_title=scrimmage.host_team.game_title,
            ).exclude(pk=scrimmage.host_team.pk)

        self.fields["opponent_team"].queryset = qs
        self.fields["opponent_team"].required = True
        self.fields["opponent_team"].empty_label = "Select your challenging squad..."
        self.fields["opponent_team"].widget.attrs.update(
            {"class": "form-select", "required": True}
        )

    def clean_opponent_team(self):
        opponent = self.cleaned_data.get("opponent_team")
        if not opponent:
            raise forms.ValidationError(
                "Please select one of your squads before accepting this challenge."
            )

        scrim = self.scrimmage or self.instance
        if scrim is not None:
            if opponent.pk == scrim.host_team.pk:
                raise forms.ValidationError("A team cannot scrimmage against itself.")
            if opponent.game_title != scrim.host_team.game_title:
                raise forms.ValidationError(
                    "Opponent squad game title must match the host squad's game title."
                )
            if _has_2hour_conflict(opponent, scrim.scheduled_at, exclude_pk=scrim.pk):
                raise forms.ValidationError(
                    f"{opponent.name} already has another scrimmage scheduled within 2 hours of this match."
                )

        return opponent


class ScrimmageStatusForm(forms.Form):
    ACTION_CHOICES = [
        (Scrimmage.Status.COMPLETED, "Completed"),
        (Scrimmage.Status.CANCELLED, "Cancelled"),
    ]
    status = forms.ChoiceField(choices=ACTION_CHOICES)
    result_summary = forms.CharField(max_length=120, required=False)

    def clean_result_summary(self):
        return (self.cleaned_data.get("result_summary") or "").strip()
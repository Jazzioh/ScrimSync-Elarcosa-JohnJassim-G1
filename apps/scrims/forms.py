from datetime import timedelta
from django import forms
from apps.accounts.models import User
from django.db.models import Q
from django.utils import timezone
from .models import (
    Availability,
    Scrimmage,
    Team,
    TeamJoinRequest,
    Tournament,
    TournamentInvite,
    TournamentRegistration,
)


def _has_2hour_conflict(team, scheduled_at, exclude_pk=None):
    window_start = scheduled_at - timedelta(hours=2)
    window_end = scheduled_at + timedelta(hours=2)
    qs = Scrimmage.objects.filter(
        Q(host_team=team) | Q(opponent_team=team),
        scheduled_at__gt=window_start,
        scheduled_at__lt=window_end,
    ).exclude(status=Scrimmage.Status.CANCELLED)
    if exclude_pk:
        qs = qs.exclude(pk=exclude_pk)
    return qs.exists()


class AvailabilityForm(forms.ModelForm):
    class Meta:
        model = Availability
        fields = ["available_date", "time_slot"]
        widgets = {
            "available_date": forms.DateInput(attrs={"class": "form-control", "type": "date"}),
            "time_slot": forms.TimeInput(attrs={"class": "form-control", "type": "time"}),
        }


class TeamForm(forms.ModelForm):
    class Meta:
        model = Team
        fields = ["name", "tag", "game_title", "skill_tier", "description"]
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control"}),
            "tag": forms.TextInput(attrs={"class": "form-control"}),
            "game_title": forms.Select(attrs={"class": "form-select"}),
            "skill_tier": forms.Select(attrs={"class": "form-select"}),
            "description": forms.Textarea(attrs={"class": "form-control", "rows": 3}),
        }


class TeamJoinRequestForm(forms.ModelForm):
    class Meta:
        model = TeamJoinRequest
        fields = ["message"]
        widgets = {
            "message": forms.TextInput(
                attrs={"class": "form-control form-control-sm", "placeholder": "Role / rank note..."}
            ),
        }


class ScrimmageForm(forms.ModelForm):
    class Meta:
        model = Scrimmage
        fields = ["host_team", "match_format", "scheduled_at", "server_region", "notes"]
        widgets = {
            "host_team": forms.Select(attrs={"class": "form-select"}),
            "match_format": forms.Select(attrs={"class": "form-select"}),
            "scheduled_at": forms.DateTimeInput(attrs={"class": "form-control", "type": "datetime-local"}),
            "server_region": forms.TextInput(attrs={"class": "form-control"}),
            "notes": forms.Textarea(attrs={"class": "form-control", "rows": 3}),
        }

    def __init__(self, *args, user=None, **kwargs):
        super().__init__(*args, **kwargs)
        if user is not None:
            role = getattr(user, "role", "")
            if getattr(user, "is_superuser", False) or role in {User.Role.ADMIN}:
                self.fields["host_team"].queryset = Team.objects.all()
            else:
                self.fields["host_team"].queryset = Team.objects.filter(manager=user)

    def clean(self):
        cleaned_data = super().clean()
        host_team = cleaned_data.get("host_team")
        scheduled_at = cleaned_data.get("scheduled_at")
        if scheduled_at and scheduled_at <= timezone.now():
            self.add_error("scheduled_at", "Scrimmages cannot be scheduled in the past.")
        if host_team and scheduled_at and _has_2hour_conflict(host_team, scheduled_at, exclude_pk=self.instance.pk):
            raise forms.ValidationError(
                f"{host_team.name} already has a scrimmage scheduled within 2 hours of this time."
            )
        return cleaned_data


class ScrimmageAcceptForm(forms.ModelForm):
    class Meta:
        model = Scrimmage
        fields = ["opponent_team"]
        widgets = {
            "opponent_team": forms.Select(attrs={"class": "form-select"}),
        }

    def __init__(self, *args, user=None, scrimmage=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.scrimmage = scrimmage
        qs = Team.objects.all()
        if user is not None:
            role = getattr(user, "role", "")
            if not (getattr(user, "is_superuser", False) or role in {User.Role.ADMIN}):
                qs = qs.filter(manager=user)
        if scrimmage is not None:
            qs = qs.filter(game_title=scrimmage.host_team.game_title).exclude(pk=scrimmage.host_team.pk)
        self.fields["opponent_team"].queryset = qs
        self.fields["opponent_team"].required = True

    def clean_opponent_team(self):
        opponent = self.cleaned_data.get("opponent_team")
        if not opponent:
            raise forms.ValidationError("Please select a team to accept this challenge.")
        if self.scrimmage:
            if opponent == self.scrimmage.host_team:
                raise forms.ValidationError("A team cannot accept its own challenge.")
            if _has_2hour_conflict(opponent, self.scrimmage.scheduled_at, exclude_pk=self.scrimmage.pk):
                raise forms.ValidationError(
                    f"{opponent.name} already has another scrimmage scheduled within 2 hours of this match."
                )
        return opponent


class ScrimmageStatusForm(forms.Form):
    ALLOWED_STATUSES = [
        (Scrimmage.Status.COMPLETED, "Completed"),
        (Scrimmage.Status.CANCELLED, "Cancelled"),
    ]
    status = forms.ChoiceField(choices=ALLOWED_STATUSES)
    result_summary = forms.CharField(
        max_length=120,
        required=False,
        widget=forms.TextInput(
            attrs={"class": "form-control form-control-sm", "placeholder": "Score / winner (e.g., 2-1 RORA)"}
        ),
    )


class TournamentForm(forms.ModelForm):
    SLOT_CHOICES = [
        (4, "4 Teams (Semifinals -> Finals)"),
        (8, "8 Teams (Quarterfinals -> Finals)"),
        (16, "16 Teams (Round of 16 -> Finals)"),
        (32, "32 Teams (Round of 32 -> Finals)"),
    ]
    max_teams = forms.TypedChoiceField(
        choices=SLOT_CHOICES,
        coerce=int,
        initial=8,
        label="Team Slot Limit",
        widget=forms.Select(attrs={"class": "form-select"}),
    )

    class Meta:
        model = Tournament
        fields = ["name", "game_title", "max_teams", "start_date", "status", "description"]
        widgets = {
            "name": forms.TextInput(attrs={"class": "form-control", "placeholder": "e.g., Cebu Collegiate Cup S1"}),
            "game_title": forms.Select(attrs={"class": "form-select"}),
            "start_date": forms.DateTimeInput(attrs={"class": "form-control", "type": "datetime-local"}),
            "status": forms.Select(attrs={"class": "form-select"}),
            "description": forms.Textarea(attrs={"class": "form-control", "rows": 3}),
        }


class TournamentInviteForm(forms.ModelForm):
    class Meta:
        model = TournamentInvite
        fields = ["team", "message"]
        widgets = {
            "team": forms.Select(attrs={"class": "form-select form-select-sm"}),
            "message": forms.TextInput(
                attrs={"class": "form-control form-control-sm", "placeholder": "Optional invite note..."}
            ),
        }

    def __init__(self, *args, tournament=None, **kwargs):
        super().__init__(*args, **kwargs)
        if tournament is not None:
            registered_ids = tournament.teams.values_list("pk", flat=True)
            pending_invite_ids = tournament.invites.filter(
                status=TournamentInvite.Status.PENDING
            ).values_list("team_id", flat=True)
            pending_reg_ids = tournament.registrations.filter(
                status=TournamentRegistration.Status.PENDING
            ).values_list("team_id", flat=True)
            self.fields["team"].queryset = (
                Team.objects.filter(game_title=tournament.game_title)
                .exclude(pk__in=registered_ids)
                .exclude(pk__in=pending_invite_ids)
                .exclude(pk__in=pending_reg_ids)
            )


class TournamentMatchForm(forms.ModelForm):
    class Meta:
        model = Scrimmage
        fields = ["host_team", "opponent_team", "match_format", "scheduled_at", "server_region", "notes"]
        widgets = {
            "host_team": forms.Select(attrs={"class": "form-select"}),
            "opponent_team": forms.Select(attrs={"class": "form-select"}),
            "match_format": forms.Select(attrs={"class": "form-select"}),
            "scheduled_at": forms.DateTimeInput(attrs={"class": "form-control", "type": "datetime-local"}),
            "server_region": forms.TextInput(attrs={"class": "form-control"}),
            "notes": forms.Textarea(attrs={"class": "form-control", "rows": 2}),
        }

    def __init__(self, *args, tournament=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.tournament = tournament
        if tournament is not None:
            registered = tournament.teams.all()
            self.fields["host_team"].queryset = registered
            self.fields["opponent_team"].queryset = registered
            self.fields["opponent_team"].required = True

    def clean(self):
        cleaned = super().clean()
        host = cleaned.get("host_team")
        opp = cleaned.get("opponent_team")
        scheduled_at = cleaned.get("scheduled_at")
        if scheduled_at and scheduled_at <= timezone.now():
            self.add_error("scheduled_at", "Tournament matches cannot be scheduled in the past.")
        if host and opp and host == opp:
            raise forms.ValidationError("A team cannot play against itself.")
        if host and scheduled_at and _has_2hour_conflict(host, scheduled_at, exclude_pk=self.instance.pk):
            raise forms.ValidationError(f"{host.name} already has a match within 2 hours of this time.")
        if opp and scheduled_at and _has_2hour_conflict(opp, scheduled_at, exclude_pk=self.instance.pk):
            raise forms.ValidationError(f"{opp.name} already has a match within 2 hours of this time.")
        return cleaned


class BracketGenerateForm(forms.Form):
    match_format = forms.ChoiceField(
        choices=Scrimmage.MatchFormat.choices,
        initial=Scrimmage.MatchFormat.BO3,
        widget=forms.Select(attrs={"class": "form-select form-select-sm"}),
    )
    first_match_time = forms.DateTimeField(
        widget=forms.DateTimeInput(attrs={"class": "form-control form-control-sm", "type": "datetime-local"}),
    )
    server_region = forms.CharField(
        max_length=60,
        initial="SEA - Singapore",
        widget=forms.TextInput(attrs={"class": "form-control form-control-sm"}),
    )
    shuffle_seeds = forms.BooleanField(required=False, initial=True)

    def clean_first_match_time(self):
        dt = self.cleaned_data["first_match_time"]
        if dt <= timezone.now():
            raise forms.ValidationError("Round 1 start time must be in the future.")
        return dt
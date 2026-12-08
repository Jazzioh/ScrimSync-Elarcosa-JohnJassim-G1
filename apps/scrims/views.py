import random
from datetime import datetime, timedelta
from django.contrib import messages
from django.contrib.auth import get_user_model
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse_lazy
from django.views import View
from django.views.generic import CreateView, DeleteView, DetailView, ListView, UpdateView
from .forms import (
    AvailabilityForm,
    BracketGenerateForm,
    ScrimmageAcceptForm,
    ScrimmageForm,
    ScrimmageStatusForm,
    TeamForm,
    TeamJoinRequestForm,
    TournamentForm,
    TournamentInviteForm,
    TournamentMatchForm,
    _has_2hour_conflict,
)
from django.utils import timezone
from django.utils.dateparse import parse_date, parse_time
from .models import Availability, Notification, notify_team
from .models import (
    Scrimmage,
    Team,
    TeamJoinRequest,
    Tournament,
    TournamentInvite,
    TournamentRegistration,
)

User = get_user_model()

MANAGER_ROLES = {User.Role.TEAM_MANAGER}
ORGANIZER_ROLES = {User.Role.ORGANIZER}
ADMIN_ROLES = {User.Role.ADMIN}


def _user_role(user):
    return getattr(user, "role", "") or ""


def _is_manager(user):
    return _user_role(user) in MANAGER_ROLES


def _is_organizer(user):
    return _user_role(user) in ORGANIZER_ROLES


def _is_admin(user):
    return bool(getattr(user, "is_superuser", False) or _user_role(user) in ADMIN_ROLES)


def _can_post_scrim(user):
    return _is_manager(user) or _is_admin(user)


def _can_accept_scrim(user, scrim):
    if scrim.tournament_id:
        return False
    if not (_is_manager(user) or _is_admin(user)):
        return False
    if scrim.host_team.manager == user and not _is_admin(user):
        return False
    return (scrim.status or "").upper() == Scrimmage.Status.OPEN


def _can_manage_scrim(user, scrim):
    if _is_admin(user):
        return True
    if scrim.tournament_id:
        return scrim.tournament.organizer == user
    return (
        scrim.host_team.manager == user
        or (scrim.opponent_team and scrim.opponent_team.manager == user)
        or scrim.created_by == user
    )


def _roster_m2m_name():
    user_model = Team._meta.get_field("manager").remote_field.model
    for field in Team._meta.many_to_many:
        if field.remote_field.model == user_model:
            return field.name
    return Team._meta.many_to_many[0].name if Team._meta.many_to_many else None


class TeamListView(LoginRequiredMixin, ListView):
    model = Team
    template_name = "scrims/team_list.html"
    context_object_name = "teams"

    def get_queryset(self):
        qs = Team.objects.select_related("manager")
        m2m_name = _roster_m2m_name()
        if m2m_name:
            qs = qs.prefetch_related(m2m_name)

        game_filter = (self.request.GET.get("game") or "").strip().upper()
        query = (self.request.GET.get("q") or "").strip()

        if game_filter and game_filter in Team.GameTitle.values:
            qs = qs.filter(game_title=game_filter)
        if query:
            qs = qs.filter(
                Q(name__icontains=query)
                | Q(tag__icontains=query)
                | Q(manager__username__icontains=query)
            )
        return qs.order_by("name")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        context["join_form"] = TeamJoinRequestForm()
        m2m_name = _roster_m2m_name()
        user = self.request.user

        if m2m_name and user.is_authenticated:
            user_teams = Team.objects.filter(**{m2m_name: user})
            context["joined_games"] = set(user_teams.values_list("game_title", flat=True))
            context["joined_team_ids"] = set(user_teams.values_list("id", flat=True))
        else:
            context["joined_games"] = set()
            context["joined_team_ids"] = set()

        managed_teams = Team.objects.all() if _is_admin(user) else Team.objects.filter(manager=user)
        context["managed_team_ids"] = set(managed_teams.values_list("id", flat=True))
        context["can_create_team"] = _is_manager(user) or _is_admin(user)
        context["can_join"] = not (_is_manager(user) or _is_organizer(user))
        context["game_choices"] = Team.GameTitle.choices
        context["selected_game"] = (self.request.GET.get("game") or "").strip().upper()
        context["search_query"] = (self.request.GET.get("q") or "").strip()

        if _is_manager(user) or _is_admin(user):
            pending_qs = TeamJoinRequest.objects.filter(
                team__in=managed_teams
            ).select_related("team", "player")
            pending_qs = pending_qs.filter(status=TeamJoinRequest.Status.PENDING).order_by("-created_at")
            context["pending_requests"] = pending_qs
        else:
            context["pending_requests"] = TeamJoinRequest.objects.none()

        return context


class TeamCreateView(LoginRequiredMixin, UserPassesTestMixin, CreateView):
    model = Team
    form_class = TeamForm
    template_name = "scrims/team_form.html"
    success_url = reverse_lazy("scrims:team_list")

    def test_func(self):
        return _is_manager(self.request.user) or _is_admin(self.request.user)

    def form_valid(self, form):
        with transaction.atomic():
            form.instance.manager = self.request.user
            response = super().form_valid(form)
        messages.success(
            self.request, f"Squad [{self.object.tag}] {self.object.name} created successfully."
        )
        return response


class TeamUpdateView(LoginRequiredMixin, UserPassesTestMixin, UpdateView):
    model = Team
    form_class = TeamForm
    template_name = "scrims/team_form.html"
    success_url = reverse_lazy("scrims:team_list")

    def test_func(self):
        team = self.get_object()
        return team.manager == self.request.user or _is_admin(self.request.user)

    def form_valid(self, form):
        with transaction.atomic():
            response = super().form_valid(form)
        messages.success(
            self.request, f"Squad [{self.object.tag}] {self.object.name} updated successfully."
        )
        return response


class TeamDeleteView(LoginRequiredMixin, UserPassesTestMixin, DeleteView):
    model = Team
    template_name = "scrims/team_confirm_delete.html"
    success_url = reverse_lazy("scrims:team_list")

    def test_func(self):
        team = self.get_object()
        return team.manager == self.request.user or _is_admin(self.request.user)

    def form_valid(self, form):
        with transaction.atomic():
            response = super().form_valid(form)
        messages.success(self.request, "Squad deleted successfully.")
        return response


class TeamMemberRemoveView(LoginRequiredMixin, View):
    http_method_names = ["post"]

    def post(self, request, pk, user_id):
        team = get_object_or_404(Team, pk=pk)
        member = get_object_or_404(User, pk=user_id)

        is_privileged = team.manager == request.user or _is_admin(request.user)
        is_self_leave = member == request.user

        if not (is_privileged or is_self_leave):
            messages.error(request, "You are not authorized to modify this squad's roster.")
            return redirect("scrims:team_list")

        m2m_name = _roster_m2m_name()
        if m2m_name and getattr(team, m2m_name).filter(pk=member.pk).exists():
            with transaction.atomic():
                getattr(team, m2m_name).remove(member)
            if is_self_leave and not is_privileged:
                messages.info(request, f"You left [{team.tag}] {team.name}.")
            else:
                messages.info(request, f"Removed {member.username} from [{team.tag}] {team.name}.")
        else:
            messages.warning(request, "Player is not currently on that squad roster.")

        return redirect("scrims:team_list")


class TeamJoinRequestCreateView(LoginRequiredMixin, View):
    http_method_names = ["post"]

    def post(self, request, pk):
        team = get_object_or_404(Team, pk=pk)

        if _is_manager(request.user) or _is_organizer(request.user):
            messages.warning(request, "Only competitive players can submit squad join requests.")
            return redirect("scrims:team_list")

        m2m_name = _roster_m2m_name()
        if team.manager == request.user or (
            m2m_name and getattr(team, m2m_name).filter(pk=request.user.pk).exists()
        ):
            messages.warning(request, "You are already part of this squad.")
            return redirect("scrims:team_list")

        if m2m_name and Team.objects.filter(
            **{m2m_name: request.user, "game_title": team.game_title}
        ).exists():
            game_label = team.get_game_title_display()
            messages.warning(request, f"You are already on an active {game_label} roster.")
            return redirect("scrims:team_list")

        if TeamJoinRequest.objects.filter(
            team=team, player=request.user, status=TeamJoinRequest.Status.PENDING
        ).exists():
            messages.warning(request, "You already have a pending join request for this squad.")
            return redirect("scrims:team_list")

        form = TeamJoinRequestForm(request.POST)
        if form.is_valid():
            with transaction.atomic():
                join_req = form.save(commit=False)
                join_req.team = team
                join_req.player = request.user
                join_req.status = TeamJoinRequest.Status.PENDING
                join_req.save()
            messages.success(request, f"Join request sent to [{team.tag}] {team.name}.")
        else:
            messages.error(request, "Could not submit join request. Please check your input.")
        return redirect("scrims:team_list")


class TeamJoinRequestRespondView(LoginRequiredMixin, View):
    http_method_names = ["post"]

    def post(self, request, pk, action=None):
        join_req = get_object_or_404(
            TeamJoinRequest.objects.select_related("team", "player"), pk=pk
        )
        team = join_req.team
        chosen_action = (action or request.POST.get("action") or "").strip().lower()

        if not (team.manager == request.user or _is_admin(request.user)):
            messages.error(
                request, "You are not authorized to manage join requests for this squad."
            )
            return redirect("scrims:team_list")

        m2m_name = _roster_m2m_name()
        with transaction.atomic():
            if chosen_action in ("accept", "approve"):
                if m2m_name and Team.objects.filter(
                    **{m2m_name: join_req.player, "game_title": team.game_title}
                ).exclude(pk=team.pk).exists():
                    messages.warning(
                        request,
                        f"{join_req.player} is already on another active squad for {team.game_title}.",
                    )
                    return redirect("scrims:team_list")

                if m2m_name:
                    getattr(team, m2m_name).add(join_req.player)
                join_req.status = TeamJoinRequest.Status.ACCEPTED
                join_req.save()
                messages.success(
                    request, f"Added {join_req.player} to [{team.tag}] {team.name}."
                )
            elif chosen_action in ("decline", "reject"):
                join_req.status = TeamJoinRequest.Status.REJECTED
                join_req.save()
                messages.info(request, f"Declined join request from {join_req.player}.")
            else:
                messages.error(request, "Invalid join request action.")
        return redirect("scrims:team_list")


class ScrimmageListView(LoginRequiredMixin, ListView):
    model = Scrimmage
    template_name = "scrims/scrimmage_list.html"
    context_object_name = "scrimmages"

    def get_queryset(self):
        qs = Scrimmage.objects.select_related(
            "tournament",
            "tournament__organizer",
            "host_team",
            "opponent_team",
            "created_by",
            "host_team__manager",
            "opponent_team__manager",
        )
        game_filter = (self.request.GET.get("game") or "").strip().upper()
        status_filter = (self.request.GET.get("status") or "").strip().upper()
        query = (self.request.GET.get("q") or "").strip()

        if game_filter and game_filter in Team.GameTitle.values:
            qs = qs.filter(host_team__game_title=game_filter)
        if status_filter and status_filter in Scrimmage.Status.values:
            qs = qs.filter(status=status_filter)
        tier_filter = (self.request.GET.get("tier") or "").strip().upper()
        if tier_filter and tier_filter in Team.SkillTier.values:
            qs = qs.filter(host_team__skill_tier=tier_filter)
        if query:
            qs = qs.filter(
                Q(host_team__name__icontains=query)
                | Q(host_team__tag__icontains=query)
                | Q(opponent_team__name__icontains=query)
                | Q(opponent_team__tag__icontains=query)
                | Q(server_region__icontains=query)
                | Q(tournament__name__icontains=query)
            )
        return qs.order_by("scheduled_at")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        scrims = list(context["scrimmages"])
        for scrim in scrims:
            scrim.can_accept = _can_accept_scrim(user, scrim)
            scrim.can_manage = _can_manage_scrim(user, scrim)
            scrim.can_complete = scrim.can_manage and scrim.status == Scrimmage.Status.ACCEPTED
            scrim.can_cancel = scrim.can_manage and scrim.status in (
                Scrimmage.Status.OPEN,
                Scrimmage.Status.ACCEPTED,
            )
        context["scrimmages"] = scrims
        context["can_post_scrim"] = _can_post_scrim(user)
        context["game_choices"] = Team.GameTitle.choices
        context["status_choices"] = Scrimmage.Status.choices
        context["tier_choices"] = Team.SkillTier.choices
        context["selected_tier"] = (self.request.GET.get("tier") or "").strip().upper()
        context["selected_game"] = (self.request.GET.get("game") or "").strip().upper()
        context["selected_status"] = (self.request.GET.get("status") or "").strip().upper()
        context["search_query"] = (self.request.GET.get("q") or "").strip()
        return context


class ScrimmageCreateView(LoginRequiredMixin, UserPassesTestMixin, CreateView):
    model = Scrimmage
    form_class = ScrimmageForm
    template_name = "scrims/scrimmage_form.html"
    success_url = reverse_lazy("scrims:scrim_list")

    def test_func(self):
        return _can_post_scrim(self.request.user)

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["user"] = self.request.user
        return kwargs

    def get_initial(self):
        initial = super().get_initial()
        day = parse_date(self.request.GET.get("date") or "")
        slot = parse_time(self.request.GET.get("time") or "")
        if day and slot:
            initial["scheduled_at"] = timezone.make_aware(datetime.combine(day, slot))
        return initial

    def form_valid(self, form):
        host_team = form.cleaned_data["host_team"]
        scheduled_at = form.cleaned_data["scheduled_at"]
        if _has_2hour_conflict(host_team, scheduled_at):
            form.add_error(
                None,
                f"{host_team.name} already has a scrimmage scheduled within 2 hours of this time.",
            )
            return self.form_invalid(form)

        if not _is_admin(self.request.user) and host_team.manager != self.request.user:
            messages.error(self.request, "You can only host scrimmages for a squad you manage.")
            return redirect("scrims:scrim_list")

        with transaction.atomic():
            form.instance.created_by = self.request.user
            form.instance.status = Scrimmage.Status.OPEN
            response = super().form_valid(form)
        messages.success(self.request, "Open scrimmage challenge posted.")
        return response


class ScrimmageUpdateView(LoginRequiredMixin, UserPassesTestMixin, UpdateView):
    model = Scrimmage
    form_class = ScrimmageForm
    template_name = "scrims/scrimmage_form.html"
    success_url = reverse_lazy("scrims:scrim_list")

    def test_func(self):
        return _can_manage_scrim(self.request.user, self.get_object())

    def get_form_class(self):
        if self.object.tournament_id:
            return TournamentMatchForm
        return ScrimmageForm

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        if self.object.tournament_id:
            kwargs["tournament"] = self.object.tournament
        else:
            kwargs["user"] = self.request.user
        return kwargs

    def form_valid(self, form):
        with transaction.atomic():
            response = super().form_valid(form)
        messages.success(self.request, "Match details updated.")
        if self.object.tournament_id:
            return redirect("scrims:tournament_detail", pk=self.object.tournament_id)
        return response


class ScrimmageAcceptView(LoginRequiredMixin, UserPassesTestMixin, UpdateView):
    model = Scrimmage
    form_class = ScrimmageAcceptForm
    template_name = "scrims/scrimmage_accept.html"
    success_url = reverse_lazy("scrims:scrim_list")

    def test_func(self):
        return _can_accept_scrim(self.request.user, self.get_object())

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["user"] = self.request.user
        kwargs["scrimmage"] = self.get_object()
        return kwargs

    def form_valid(self, form):
        with transaction.atomic():
            locked_scrim = Scrimmage.objects.select_for_update().get(pk=self.object.pk)
            if (locked_scrim.status or "").upper() != Scrimmage.Status.OPEN:
                messages.warning(self.request, "This challenge has already been accepted or closed.")
                return redirect(self.success_url)

            opponent = form.cleaned_data["opponent_team"]
            if _has_2hour_conflict(opponent, locked_scrim.scheduled_at, exclude_pk=locked_scrim.pk):
                form.add_error(
                    "opponent_team",
                    f"{opponent.name} already has another scrimmage scheduled within 2 hours of this match.",
                )
                return self.form_invalid(form)

            locked_scrim.opponent_team = opponent
            locked_scrim.status = Scrimmage.Status.ACCEPTED
            locked_scrim.save(update_fields=["opponent_team", "status", "updated_at"])

        messages.success(
            self.request,
            f"Challenge accepted by [{opponent.tag}] {opponent.name}. Match confirmed.",
        )
        when = timezone.localtime(locked_scrim.scheduled_at)
        text = f"Match confirmed: [{locked_scrim.host_team.tag}] vs [{opponent.tag}] on {when:%b %d, %H:%M}."
        notify_team(locked_scrim.host_team, text)
        notify_team(opponent, text)
        return redirect(self.success_url)


class ScrimmageStatusUpdateView(LoginRequiredMixin, View):
    http_method_names = ["post"]

    def post(self, request, pk):
        scrim = get_object_or_404(
            Scrimmage.objects.select_related("tournament", "host_team", "opponent_team"), pk=pk
        )
        next_url = request.POST.get("next") or (
            reverse_lazy("scrims:tournament_detail", kwargs={"pk": scrim.tournament_id})
            if scrim.tournament_id
            else reverse_lazy("scrims:scrim_list")
        )

        if not _can_manage_scrim(request.user, scrim):
            messages.error(request, "You are not authorized to update this match's status.")
            return redirect(next_url)

        form = ScrimmageStatusForm(request.POST)
        if not form.is_valid():
            messages.error(request, "Invalid match status update.")
            return redirect(next_url)

        new_status = form.cleaned_data["status"]
        result_summary = form.cleaned_data["result_summary"]

        if new_status == Scrimmage.Status.COMPLETED and scrim.status != Scrimmage.Status.ACCEPTED:
            messages.warning(request, "Only confirmed/accepted matches can be marked as completed.")
            return redirect(next_url)

        with transaction.atomic():
            scrim.status = new_status
            if result_summary:
                prefix = f"[Result: {result_summary}]"
                scrim.notes = f"{prefix} {scrim.notes}".strip() if scrim.notes else prefix
            scrim.save(update_fields=["status", "notes", "updated_at"])

        label = "completed" if new_status == Scrimmage.Status.COMPLETED else "cancelled"
        messages.success(request, f"Match marked as {label}.")
        when = timezone.localtime(scrim.scheduled_at)
        opponent_tag = scrim.opponent_team.tag if scrim.opponent_team else "TBD"
        text = f"Match {label}: [{scrim.host_team.tag}] vs [{opponent_tag}] on {when:%b %d, %H:%M}."
        notify_team(scrim.host_team, text)
        if scrim.opponent_team:
            notify_team(scrim.opponent_team, text)
        return redirect(next_url)


class ScrimmageDeleteView(LoginRequiredMixin, UserPassesTestMixin, DeleteView):
    model = Scrimmage
    template_name = "scrims/scrimmage_confirm_delete.html"
    success_url = reverse_lazy("scrims:scrim_list")

    def test_func(self):
        return _can_manage_scrim(self.request.user, self.get_object())

    def form_valid(self, form):
        tournament_id = self.object.tournament_id
        with transaction.atomic():
            response = super().form_valid(form)
        messages.success(self.request, "Match record deleted.")
        if tournament_id:
            return redirect("scrims:tournament_detail", pk=tournament_id)
        return response


class NotificationListView(LoginRequiredMixin, ListView):
    template_name = "scrims/notification_list.html"
    context_object_name = "notifications"

    def get_queryset(self):
        return Notification.objects.filter(recipient=self.request.user)

    def get_context_data(self, **kwargs):
        ctx = super().get_context_data(**kwargs)
        items = list(ctx["object_list"])
        unread_ids = {n.pk for n in items if not n.is_read}
        if unread_ids:
            Notification.objects.filter(pk__in=unread_ids).update(is_read=True)
        ctx["unread_ids"] = unread_ids
        return ctx


def _matching_slots(team):
    """Other teams in the same game and skill tier that share an open date and time with this team."""
    own = {(a.available_date, a.time_slot) for a in team.availabilities.all()}
    if not own:
        return []
    others = (
        Availability.objects.filter(team__game_title=team.game_title, team__skill_tier=team.skill_tier)
        .exclude(team=team)
        .select_related("team")
    )
    return [a for a in others if (a.available_date, a.time_slot) in own]


class AvailabilityView(LoginRequiredMixin, UserPassesTestMixin, View):
    template_name = "scrims/availability.html"

    def test_func(self):
        return _is_manager(self.request.user)

    def _team(self):
        return Team.objects.filter(manager=self.request.user).order_by("name").first()

    def _render(self, request, form):
        team = self._team()
        context = {"team": team, "form": form}
        if team:
            context["slots"] = team.availabilities.all()
            context["matches"] = _matching_slots(team)
        return render(request, self.template_name, context)

    def get(self, request):
        return self._render(request, AvailabilityForm())

    def post(self, request):
        team = self._team()
        if team is None:
            messages.error(request, "You need a squad before you can set availability.")
            return redirect("scrims:availability")
        form = AvailabilityForm(request.POST)
        if form.is_valid():
            slot = form.save(commit=False)
            slot.team = team
            try:
                slot.save()
                messages.success(request, "Availability slot added.")
                return redirect("scrims:availability")
            except IntegrityError:
                form.add_error(None, "This slot is already on your calendar.")
        return self._render(request, form)


class AvailabilityDeleteView(LoginRequiredMixin, View):
    http_method_names = ["post"]

    def post(self, request, pk):
        slot = get_object_or_404(Availability.objects.select_related("team"), pk=pk)
        if slot.team.manager != request.user:
            messages.error(request, "You can only remove slots from your own squad.")
        else:
            slot.delete()
            messages.info(request, "Availability slot removed.")
        return redirect("scrims:availability")


class TournamentListView(LoginRequiredMixin, ListView):
    model = Tournament
    template_name = "scrims/tournament_list.html"
    context_object_name = "tournaments"

    def get_queryset(self):
        return Tournament.objects.select_related("organizer").prefetch_related("teams")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        context["can_create_tournament"] = _is_organizer(user) or _is_admin(user)
        return context


class TournamentCreateView(LoginRequiredMixin, UserPassesTestMixin, CreateView):
    model = Tournament
    form_class = TournamentForm
    template_name = "scrims/tournament_form.html"
    success_url = reverse_lazy("scrims:tournament_list")

    def test_func(self):
        return _is_organizer(self.request.user) or _is_admin(self.request.user)

    def form_valid(self, form):
        form.instance.organizer = self.request.user
        messages.success(self.request, f"Tournament '{form.instance.name}' created ({form.instance.max_teams} slots).")
        return super().form_valid(form)


class TournamentDetailView(LoginRequiredMixin, DetailView):
    model = Tournament
    template_name = "scrims/tournament_detail.html"
    context_object_name = "tournament"

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        tournament = self.object
        user = self.request.user
        is_owner = tournament.organizer == user or _is_admin(user)
        registered_teams = tournament.teams.select_related("manager").prefetch_related("players")

        context["is_tournament_organizer"] = is_owner
        context["registered_teams"] = registered_teams
        context["matches"] = tournament.matches.select_related(
            "host_team", "opponent_team"
        ).order_by("round_number", "scheduled_at")
        context["match_form"] = TournamentMatchForm(tournament=tournament) if is_owner else None
        context["invite_form"] = (
            TournamentInviteForm(tournament=tournament) if (is_owner and not tournament.is_full) else None
        )
        context["bracket_form"] = (
            BracketGenerateForm() if (is_owner and registered_teams.count() >= 2) else None
        )
        context["pending_invites"] = (
            tournament.invites.filter(status=TournamentInvite.Status.PENDING).select_related("team", "team__manager")
            if is_owner
            else TournamentInvite.objects.none()
        )
        context["pending_registrations"] = (
            tournament.registrations.filter(status=TournamentRegistration.Status.PENDING).select_related(
                "team", "team__manager"
            )
            if is_owner
            else TournamentRegistration.objects.none()
        )

        if _is_manager(user):
            excluded_ids = (
                set(tournament.teams.values_list("pk", flat=True))
                | set(
                    tournament.registrations.filter(
                        status=TournamentRegistration.Status.PENDING
                    ).values_list("team_id", flat=True)
                )
            )
            context["eligible_teams"] = Team.objects.filter(
                manager=user, game_title=tournament.game_title
            ).exclude(pk__in=excluded_ids)
            context["manager_pending_registrations"] = tournament.registrations.filter(
                team__manager=user, status=TournamentRegistration.Status.PENDING
            ).select_related("team")
            context["manager_pending_invites"] = tournament.invites.filter(
                team__manager=user, status=TournamentInvite.Status.PENDING
            ).select_related("team")
        else:
            context["eligible_teams"] = Team.objects.none()
            context["manager_pending_registrations"] = TournamentRegistration.objects.none()
            context["manager_pending_invites"] = TournamentInvite.objects.none()
        return context


class TournamentDeleteView(LoginRequiredMixin, UserPassesTestMixin, DeleteView):
    model = Tournament
    template_name = "scrims/tournament_confirm_delete.html"
    success_url = reverse_lazy("scrims:tournament_list")

    def test_func(self):
        tournament = self.get_object()
        return tournament.organizer == self.request.user or _is_admin(self.request.user)

    def form_valid(self, form):
        tournament_name = self.object.name
        with transaction.atomic():
            response = super().form_valid(form)
        messages.success(
            self.request,
            f"Tournament '{tournament_name}' and its scheduled matches have been deleted.",
        )
        return response


class TournamentRegisterTeamView(LoginRequiredMixin, View):
    """Submits a PENDING registration application from a Team Manager for Organizer approval."""

    http_method_names = ["post"]

    def post(self, request, pk):
        tournament = get_object_or_404(Tournament, pk=pk)
        team = get_object_or_404(Team, pk=request.POST.get("team_id"), manager=request.user)
        note = (request.POST.get("note") or "").strip()[:255]

        if tournament.status != Tournament.Status.OPEN:
            messages.error(request, "Registration for this tournament is closed.")
        elif tournament.is_full:
            messages.error(request, f"{tournament.name} has reached its {tournament.max_teams}-team cap.")
        elif team.game_title != tournament.game_title:
            messages.error(request, "Team game title does not match this tournament.")
        elif tournament.teams.filter(pk=team.pk).exists():
            messages.warning(request, f"[{team.tag}] {team.name} is already confirmed in this tournament.")
        elif TournamentRegistration.objects.filter(
            tournament=tournament, team=team, status=TournamentRegistration.Status.PENDING
        ).exists():
            messages.warning(request, f"[{team.tag}] {team.name} already has a pending application.")
        else:
            TournamentRegistration.objects.create(
                tournament=tournament,
                team=team,
                note=note,
                status=TournamentRegistration.Status.PENDING,
            )
            messages.success(
                request,
                f"Registration submitted for [{team.tag}] {team.name}. Awaiting Organizer approval.",
            )
        return redirect("scrims:tournament_detail", pk=pk)


class TournamentRegistrationRespondView(LoginRequiredMixin, View):
    """Allows ONLY the tournament creator to Approve or Reject pending team registrations."""

    http_method_names = ["post"]

    def post(self, request, pk):
        reg = get_object_or_404(
            TournamentRegistration.objects.select_related("tournament", "team"), pk=pk
        )
        tournament = reg.tournament
        if not (tournament.organizer == request.user or _is_admin(request.user)):
            messages.error(request, "Only the tournament organizer can review registrations.")
            return redirect("scrims:tournament_detail", pk=tournament.pk)

        action = (request.POST.get("action") or "").strip().lower()
        with transaction.atomic():
            locked_tournament = Tournament.objects.select_for_update().get(pk=tournament.pk)
            if action == "approve":
                if locked_tournament.is_full:
                    messages.error(
                        request,
                        f"Cannot approve: {locked_tournament.name} is already at its {locked_tournament.max_teams}-team limit.",
                    )
                    return redirect("scrims:tournament_detail", pk=tournament.pk)
                reg.status = TournamentRegistration.Status.APPROVED
                reg.save(update_fields=["status"])
                locked_tournament.teams.add(reg.team)
                TournamentInvite.objects.filter(
                    tournament=locked_tournament,
                    team=reg.team,
                    status=TournamentInvite.Status.PENDING,
                ).update(status=TournamentInvite.Status.ACCEPTED)
                messages.success(
                    request,
                    f"Approved [{reg.team.tag}] {reg.team.name} ({locked_tournament.teams.count()}/{locked_tournament.max_teams} slots filled).",
                )
            elif action == "reject":
                reg.status = TournamentRegistration.Status.REJECTED
                reg.save(update_fields=["status"])
                messages.info(request, f"Rejected registration from [{reg.team.tag}] {reg.team.name}.")
            else:
                messages.error(request, "Invalid registration decision.")
        return redirect("scrims:tournament_detail", pk=tournament.pk)


class TournamentInviteCreateView(LoginRequiredMixin, View):
    http_method_names = ["post"]

    def post(self, request, pk):
        tournament = get_object_or_404(Tournament, pk=pk)
        if not (tournament.organizer == request.user or _is_admin(request.user)):
            messages.error(request, "Only the tournament organizer can invite teams.")
            return redirect("scrims:tournament_detail", pk=pk)

        if tournament.is_full:
            messages.error(request, f"{tournament.name} is already full ({tournament.max_teams}/{tournament.max_teams}).")
            return redirect("scrims:tournament_detail", pk=pk)

        form = TournamentInviteForm(request.POST, tournament=tournament)
        if form.is_valid():
            team = form.cleaned_data["team"]
            if tournament.teams.filter(pk=team.pk).exists():
                messages.warning(request, f"[{team.tag}] {team.name} is already registered.")
            elif TournamentInvite.objects.filter(
                tournament=tournament, team=team, status=TournamentInvite.Status.PENDING
            ).exists():
                messages.warning(request, f"[{team.tag}] {team.name} already has a pending invite.")
            else:
                invite = form.save(commit=False)
                invite.tournament = tournament
                invite.invited_by = request.user
                invite.status = TournamentInvite.Status.PENDING
                invite.save()
                messages.success(
                    request,
                    f"Invitation sent to [{team.tag}] {team.name} (Manager: {team.manager.username}).",
                )
        else:
            messages.error(request, "Could not send invite. Please select an eligible team.")
        return redirect("scrims:tournament_detail", pk=pk)


class TournamentInviteRespondView(LoginRequiredMixin, View):
    http_method_names = ["post"]

    def post(self, request, pk):
        invite = get_object_or_404(
            TournamentInvite.objects.select_related("tournament", "team"), pk=pk
        )
        next_url = request.POST.get("next") or reverse_lazy(
            "scrims:tournament_detail", kwargs={"pk": invite.tournament_id}
        )

        if not (invite.team.manager == request.user or _is_admin(request.user)):
            messages.error(request, "Only the invited team's manager can respond to this invitation.")
            return redirect(next_url)

        action = (request.POST.get("action") or "").strip().lower()
        with transaction.atomic():
            locked_tournament = Tournament.objects.select_for_update().get(pk=invite.tournament_id)
            if action == "accept":
                if locked_tournament.is_full:
                    messages.error(
                        request,
                        f"Cannot accept: {locked_tournament.name} has already reached its {locked_tournament.max_teams}-team limit.",
                    )
                    return redirect(next_url)
                invite.status = TournamentInvite.Status.ACCEPTED
                invite.save(update_fields=["status"])
                locked_tournament.teams.add(invite.team)
                TournamentRegistration.objects.filter(
                    tournament=locked_tournament,
                    team=invite.team,
                    status=TournamentRegistration.Status.PENDING,
                ).update(status=TournamentRegistration.Status.APPROVED)
                messages.success(
                    request,
                    f"[{invite.team.tag}] {invite.team.name} accepted the invite to {locked_tournament.name}!",
                )
            elif action == "decline":
                invite.status = TournamentInvite.Status.DECLINED
                invite.save(update_fields=["status"])
                messages.info(
                    request,
                    f"Declined tournament invitation for [{invite.team.tag}] {invite.team.name}.",
                )
            else:
                messages.error(request, "Invalid invitation response.")
        return redirect(next_url)


class TournamentDisqualifyTeamView(LoginRequiredMixin, View):
    http_method_names = ["post"]

    def post(self, request, pk, team_id):
        tournament = get_object_or_404(Tournament, pk=pk)
        if not (tournament.organizer == request.user or _is_admin(request.user)):
            messages.error(request, "Only the organizer who created this tournament can disqualify teams.")
            return redirect("scrims:tournament_detail", pk=pk)

        team = get_object_or_404(Team, pk=team_id)
        with transaction.atomic():
            tournament.teams.remove(team)
            tournament.matches.filter(
                Q(host_team=team) | Q(opponent_team=team),
                status__in=[Scrimmage.Status.OPEN, Scrimmage.Status.ACCEPTED],
            ).update(status=Scrimmage.Status.CANCELLED)

        messages.warning(
            request,
            f"Disqualified [{team.tag}] {team.name} from {tournament.name} and cancelled their pending matches.",
        )
        return redirect("scrims:tournament_detail", pk=pk)


class TournamentMatchCreateView(LoginRequiredMixin, View):
    http_method_names = ["post"]

    def post(self, request, pk):
        tournament = get_object_or_404(Tournament, pk=pk)
        if not (tournament.organizer == request.user or _is_admin(request.user)):
            messages.error(request, "Only the organizer who created this tournament can schedule matches.")
            return redirect("scrims:tournament_detail", pk=pk)

        form = TournamentMatchForm(request.POST, tournament=tournament)
        if form.is_valid():
            match = form.save(commit=False)
            match.tournament = tournament
            match.created_by = request.user
            match.status = Scrimmage.Status.ACCEPTED
            match.save()
            messages.success(request, "Official tournament match scheduled.")
        else:
            for err in form.non_field_errors():
                messages.error(request, err)
            for field, errs in form.errors.items():
                if field != "__all__":
                    for err in errs:
                        messages.error(request, f"{field}: {err}")
        return redirect("scrims:tournament_detail", pk=pk)


class TournamentGenerateBracketView(LoginRequiredMixin, View):
    """Auto-pairs confirmed tournament teams into Round 1 matches (with bye handling for odd counts)."""

    http_method_names = ["post"]

    def post(self, request, pk):
        tournament = get_object_or_404(Tournament, pk=pk)
        if not (tournament.organizer == request.user or _is_admin(request.user)):
            messages.error(request, "Only the tournament organizer can generate brackets.")
            return redirect("scrims:tournament_detail", pk=pk)

        if tournament.matches.filter(round_number=1).exclude(status=Scrimmage.Status.CANCELLED).exists():
            messages.warning(request, "Active Round 1 bracket matches already exist for this tournament.")
            return redirect("scrims:tournament_detail", pk=pk)

        form = BracketGenerateForm(request.POST)
        if not form.is_valid():
            for field, errs in form.errors.items():
                for err in errs:
                    messages.error(request, f"{field}: {err}")
            return redirect("scrims:tournament_detail", pk=pk)

        teams = list(tournament.teams.all())
        if len(teams) < 2:
            messages.error(request, "At least 2 confirmed teams are required to generate Round 1 matches.")
            return redirect("scrims:tournament_detail", pk=pk)

        if form.cleaned_data["shuffle_seeds"]:
            random.shuffle(teams)

        match_format = form.cleaned_data["match_format"]
        base_time = form.cleaned_data["first_match_time"]
        server_region = form.cleaned_data["server_region"]

        bye_team = teams.pop() if len(teams) % 2 == 1 else None
        created_count = 0

        with transaction.atomic():
            for idx in range(0, len(teams), 2):
                team_a = teams[idx]
                team_b = teams[idx + 1]
                slot_time = base_time + timedelta(hours=2 * (idx // 2))
                Scrimmage.objects.create(
                    tournament=tournament,
                    round_number=1,
                    host_team=team_a,
                    opponent_team=team_b,
                    created_by=request.user,
                    match_format=match_format,
                    scheduled_at=slot_time,
                    server_region=server_region,
                    notes=f"Round 1 — Match {(idx // 2) + 1}",
                    status=Scrimmage.Status.ACCEPTED,
                )
                created_count += 1

            if tournament.status == Tournament.Status.OPEN:
                tournament.status = Tournament.Status.ONGOING
                tournament.save(update_fields=["status"])

        msg = f"Generated {created_count} Round 1 bracket match(es) and set tournament status to Ongoing."
        if bye_team:
            msg += f" [{bye_team.tag}] {bye_team.name} received a Round 1 bye."
        messages.success(request, msg)
        return redirect("scrims:tournament_detail", pk=pk)
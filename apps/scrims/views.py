from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.db import transaction
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse_lazy
from django.views import View
from django.views.generic import CreateView, DeleteView, ListView, UpdateView
from .forms import ScrimmageAcceptForm, ScrimmageForm, TeamForm, TeamJoinRequestForm
from .models import Scrimmage, Team, TeamJoinRequest

MANAGER_ROLES = {"TEAM_MANAGER", "MANAGER"}
ORGANIZER_ROLES = {"TOURNAMENT_ORGANIZER", "ORGANIZER"}
ADMIN_ROLES = {"SYSTEM_ADMIN", "ADMIN"}


def _user_role(user):
    return getattr(user, "role", "") or ""


def _is_manager(user):
    return _user_role(user) in MANAGER_ROLES


def _is_organizer(user):
    return _user_role(user) in ORGANIZER_ROLES


def _is_admin(user):
    return bool(getattr(user, "is_superuser", False) or _user_role(user) in ADMIN_ROLES)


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

        if _is_manager(user) or _is_admin(user):
            managed_teams = (
                Team.objects.all() if _is_admin(user) else Team.objects.filter(manager=user)
            )
            pending_qs = TeamJoinRequest.objects.filter(
                team__in=managed_teams
            ).select_related("team", "player")
            if "status" in [f.name for f in TeamJoinRequest._meta.fields]:
                pending_qs = pending_qs.filter(status__iexact="PENDING")
            if "created_at" in [f.name for f in TeamJoinRequest._meta.fields]:
                pending_qs = pending_qs.order_by("-created_at")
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
            game_label = (
                team.get_game_title_display()
                if hasattr(team, "get_game_title_display")
                else team.game_title
            )
            messages.warning(request, f"You are already on an active {game_label} roster.")
            return redirect("scrims:team_list")

        existing_filter = {"team": team, "player": request.user}
        if "status" in [f.name for f in TeamJoinRequest._meta.fields]:
            existing_filter["status__iexact"] = "PENDING"
        if TeamJoinRequest.objects.filter(**existing_filter).exists():
            messages.warning(request, "You already have a pending join request for this squad.")
            return redirect("scrims:team_list")

        form = TeamJoinRequestForm(request.POST)
        if form.is_valid():
            with transaction.atomic():
                join_req = form.save(commit=False)
                join_req.team = team
                join_req.player = request.user
                if "status" in [f.name for f in TeamJoinRequest._meta.fields]:
                    join_req.status = "PENDING"
                join_req.save()
            messages.success(request, f"Join request sent to [{team.tag}] {team.name}.")
        else:
            messages.error(request, "Could not submit join request. Please check your input.")
        return redirect("scrims:team_list")


class TeamJoinRequestActionView(LoginRequiredMixin, View):
    http_method_names = ["post"]

    def post(self, request, pk, action):
        join_req = get_object_or_404(
            TeamJoinRequest.objects.select_related("team", "player"), pk=pk
        )
        team = join_req.team

        if not (team.manager == request.user or _is_admin(request.user)):
            messages.error(
                request, "You are not authorized to manage join requests for this squad."
            )
            return redirect("scrims:team_list")

        m2m_name = _roster_m2m_name()
        with transaction.atomic():
            if action.lower() == "accept":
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
                if "status" in [f.name for f in TeamJoinRequest._meta.fields]:
                    join_req.status = "ACCEPTED"
                    join_req.save()
                messages.success(
                    request, f"Added {join_req.player} to [{team.tag}] {team.name}."
                )
            elif action.lower() == "decline":
                if "status" in [f.name for f in TeamJoinRequest._meta.fields]:
                    join_req.status = "DECLINED"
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
        return Scrimmage.objects.select_related(
            "host_team", "opponent_team", "created_by"
        ).order_by("scheduled_at")

    def get_context_data(self, **kwargs):
        context = super().get_context_data(**kwargs)
        user = self.request.user
        context["can_manage_scrims"] = (
            _is_manager(user) or _is_organizer(user) or _is_admin(user)
        )
        context["managed_team_ids"] = set(
            Team.objects.filter(manager=user).values_list("id", flat=True)
        )
        return context


class ScrimmageCreateView(LoginRequiredMixin, UserPassesTestMixin, CreateView):
    model = Scrimmage
    form_class = ScrimmageForm
    template_name = "scrims/scrimmage_form.html"
    success_url = reverse_lazy("scrims:scrim_list")

    def test_func(self):
        return _is_manager(self.request.user) or _is_admin(self.request.user)

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["user"] = self.request.user
        return kwargs

    def form_valid(self, form):
        if (
            not _is_admin(self.request.user)
            and form.cleaned_data["host_team"].manager != self.request.user
        ):
            messages.error(self.request, "You can only host scrimmages for a squad you manage.")
            return redirect("scrims:scrim_list")

        with transaction.atomic():
            form.instance.created_by = self.request.user
            if "status" in [f.name for f in Scrimmage._meta.fields] and not form.instance.status:
                form.instance.status = "OPEN"
            response = super().form_valid(form)
        messages.success(self.request, "Open scrimmage challenge posted.")
        return response


class ScrimmageUpdateView(LoginRequiredMixin, UserPassesTestMixin, UpdateView):
    model = Scrimmage
    form_class = ScrimmageForm
    template_name = "scrims/scrimmage_form.html"
    success_url = reverse_lazy("scrims:scrim_list")

    def test_func(self):
        scrim = self.get_object()
        user = self.request.user
        return (
            scrim.host_team.manager == user
            or scrim.created_by == user
            or _is_organizer(user)
            or _is_admin(user)
        )

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["user"] = self.request.user
        return kwargs

    def form_valid(self, form):
        with transaction.atomic():
            response = super().form_valid(form)
        messages.success(self.request, "Scrimmage details updated.")
        return response


class ScrimmageAcceptView(LoginRequiredMixin, UserPassesTestMixin, UpdateView):
    model = Scrimmage
    form_class = ScrimmageAcceptForm
    template_name = "scrims/scrimmage_accept.html"
    success_url = reverse_lazy("scrims:scrim_list")

    def test_func(self):
        scrim = self.get_object()
        user = self.request.user
        if not (_is_manager(user) or _is_admin(user)):
            return False
        if scrim.host_team.manager == user and not _is_admin(user):
            return False
        if "status" in [f.name for f in Scrimmage._meta.fields]:
            if (scrim.status or "").upper() != "OPEN":
                return False
        return True

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["user"] = self.request.user
        kwargs["scrimmage"] = self.get_object()
        return kwargs

    def form_valid(self, form):
        with transaction.atomic():
            scrim = form.save(commit=False)
            if "status" in [f.name for f in Scrimmage._meta.fields]:
                scrim.status = "CONFIRMED"
            scrim.save()
        messages.success(
            self.request,
            f"Challenge accepted by [{scrim.opponent_team.tag}] {scrim.opponent_team.name}. Match confirmed.",
        )
        return redirect(self.success_url)


class ScrimmageDeleteView(LoginRequiredMixin, UserPassesTestMixin, DeleteView):
    model = Scrimmage
    template_name = "scrims/scrimmage_confirm_delete.html"
    success_url = reverse_lazy("scrims:scrim_list")

    def test_func(self):
        scrim = self.get_object()
        user = self.request.user
        return (
            scrim.host_team.manager == user
            or scrim.created_by == user
            or _is_organizer(user)
            or _is_admin(user)
        )

    def form_valid(self, form):
        with transaction.atomic():
            response = super().form_valid(form)
        messages.success(self.request, "Scrimmage record cancelled and deleted.")
        return response
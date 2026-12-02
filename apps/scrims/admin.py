from django.contrib import admin
from .models import (
    Scrimmage,
    Team,
    TeamJoinRequest,
    Tournament,
    TournamentInvite,
    TournamentRegistration,
)


@admin.register(Team)
class TeamAdmin(admin.ModelAdmin):
    list_display = ("name", "tag", "game_title", "skill_tier", "manager", "created_at")
    search_fields = ("name", "tag", "manager__username")
    list_filter = ("game_title", "skill_tier")


@admin.register(TeamJoinRequest)
class TeamJoinRequestAdmin(admin.ModelAdmin):
    list_display = ("team", "player", "status", "created_at")
    list_filter = ("status",)


@admin.register(Tournament)
class TournamentAdmin(admin.ModelAdmin):
    list_display = ("name", "game_title", "organizer", "max_teams", "status", "start_date")
    search_fields = ("name", "organizer__username")
    list_filter = ("game_title", "status")


@admin.register(TournamentRegistration)
class TournamentRegistrationAdmin(admin.ModelAdmin):
    list_display = ("tournament", "team", "status", "created_at")
    list_filter = ("status",)


@admin.register(TournamentInvite)
class TournamentInviteAdmin(admin.ModelAdmin):
    list_display = ("tournament", "team", "invited_by", "status", "created_at")
    list_filter = ("status",)


@admin.register(Scrimmage)
class ScrimmageAdmin(admin.ModelAdmin):
    list_display = ("host_team", "opponent_team", "tournament", "round_number", "match_format", "status", "scheduled_at")
    list_filter = ("status", "match_format")
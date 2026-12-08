from django.urls import path
from . import views

app_name = "scrims"

urlpatterns = [
    path("", views.ScrimmageListView.as_view(), name="scrim_list"),
    path("notifications/", views.NotificationListView.as_view(), name="notifications"),
    path("availability/", views.AvailabilityView.as_view(), name="availability"),
    path("availability/<int:pk>/delete/", views.AvailabilityDeleteView.as_view(), name="availability_delete"),
    path("create/", views.ScrimmageCreateView.as_view(), name="scrim_create"),
    path("<int:pk>/edit/", views.ScrimmageUpdateView.as_view(), name="scrim_edit"),
    path("<int:pk>/accept/", views.ScrimmageAcceptView.as_view(), name="scrim_accept"),
    path("<int:pk>/status/", views.ScrimmageStatusUpdateView.as_view(), name="scrim_status"),
    path("<int:pk>/delete/", views.ScrimmageDeleteView.as_view(), name="scrim_delete"),
    path("teams/", views.TeamListView.as_view(), name="team_list"),
    path("teams/create/", views.TeamCreateView.as_view(), name="team_create"),
    path("teams/<int:pk>/edit/", views.TeamUpdateView.as_view(), name="team_edit"),
    path("teams/<int:pk>/delete/", views.TeamDeleteView.as_view(), name="team_delete"),
    path("teams/<int:pk>/join/", views.TeamJoinRequestCreateView.as_view(), name="team_join_request"),
    path("teams/<int:pk>/members/<int:user_id>/remove/", views.TeamMemberRemoveView.as_view(), name="team_member_remove"),
    path("join-requests/<int:pk>/respond/", views.TeamJoinRequestRespondView.as_view(), name="team_join_respond"),
    path("tournaments/", views.TournamentListView.as_view(), name="tournament_list"),
    path("tournaments/create/", views.TournamentCreateView.as_view(), name="tournament_create"),
    path("tournaments/<int:pk>/", views.TournamentDetailView.as_view(), name="tournament_detail"),
    path("tournaments/<int:pk>/delete/", views.TournamentDeleteView.as_view(), name="tournament_delete"),
    path("tournaments/<int:pk>/invite/", views.TournamentInviteCreateView.as_view(), name="tournament_invite_create"),
    path("tournament-invites/<int:pk>/respond/", views.TournamentInviteRespondView.as_view(), name="tournament_invite_respond"),
    path("tournaments/<int:pk>/register/", views.TournamentRegisterTeamView.as_view(), name="tournament_register_team"),
    path("tournament-registrations/<int:pk>/respond/", views.TournamentRegistrationRespondView.as_view(), name="tournament_registration_respond"),
    path("tournaments/<int:pk>/disqualify/<int:team_id>/", views.TournamentDisqualifyTeamView.as_view(), name="tournament_disqualify_team"),
    path("tournaments/<int:pk>/matches/create/", views.TournamentMatchCreateView.as_view(), name="tournament_match_create"),
    path("tournaments/<int:pk>/generate-bracket/", views.TournamentGenerateBracketView.as_view(), name="tournament_generate_bracket"),
]
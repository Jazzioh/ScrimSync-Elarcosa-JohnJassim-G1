import inspect
from datetime import timedelta
from django import forms as django_forms
from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone
from apps.accounts import forms as account_forms
from apps.scrims.models import Scrimmage, Team, TeamJoinRequest

User = get_user_model()


class ScrimSyncHardeningTests(TestCase):
    def setUp(self):
        self.manager1 = User.objects.create_user(
            username="mgr_host",
            email="mgr_host@scrimsync.test",
            password="TestPassword123!",
            role="TEAM_MANAGER",
        )
        self.manager2 = User.objects.create_user(
            username="mgr_challenger",
            email="mgr_challenger@scrimsync.test",
            password="TestPassword123!",
            role="TEAM_MANAGER",
        )
        self.player1 = User.objects.create_user(
            username="pro_player",
            email="pro_player@scrimsync.test",
            password="TestPassword123!",
            role="COMPETITIVE_PLAYER",
        )

        self.team1 = Team.objects.create(
            name="Aurora Gaming PH",
            tag="RORA",
            game_title="MLBB",
            manager=self.manager1,
        )
        self.team2 = Team.objects.create(
            name="Exceed Esports",
            tag="EXE",
            game_title="MLBB",
            manager=self.manager2,
        )
        self.future_time = timezone.now() + timedelta(days=2)

    def _scrim_payload(self, team, dt, region="Asia Pacific", notes="Scrim block"):
        local_dt = timezone.localtime(dt)
        return {
            "host_team": team.pk,
            "scheduled_at": local_dt.strftime("%Y-%m-%dT%H:%M"),
            "match_format": "BO3",
            "server_region": region,
            "notes": notes,
        }

    def test_01_login_required_for_scrim_list_and_create(self):
        """Unauthenticated visitors are redirected to the login page."""
        res_list = self.client.get(reverse("scrims:scrim_list"))
        res_create = self.client.get(reverse("scrims:scrim_create"))
        self.assertEqual(res_list.status_code, 302)
        self.assertIn("/accounts/login/", res_list.url)
        self.assertEqual(res_create.status_code, 302)

    def test_02_create_scrimmage_valid_input(self):
        """Team Manager can create a valid open scrimmage challenge in the future."""
        self.client.login(username="mgr_host", password="TestPassword123!")
        response = self.client.post(
            reverse("scrims:scrim_create"),
            self._scrim_payload(self.team1, self.future_time),
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(Scrimmage.objects.count(), 1)
        self.assertEqual(Scrimmage.objects.first().status, "OPEN")

    def test_03_create_scrimmage_rejects_past_date(self):
        """Server-side validation rejects scrimmages scheduled in the past."""
        self.client.login(username="mgr_host", password="TestPassword123!")
        past_time = timezone.now() - timedelta(hours=3)
        response = self.client.post(
            reverse("scrims:scrim_create"),
            self._scrim_payload(self.team1, past_time),
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Scrimmage.objects.count(), 0)

    def test_04_create_scrimmage_rejects_host_2hour_conflict(self):
        """Host squad cannot post a second scrimmage within +/- 2 hours of an existing match."""
        Scrimmage.objects.create(
            host_team=self.team1,
            scheduled_at=self.future_time,
            match_format="BO3",
            server_region="Asia Pacific",
            created_by=self.manager1,
        )
        self.client.login(username="mgr_host", password="TestPassword123!")
        response = self.client.post(
            reverse("scrims:scrim_create"),
            self._scrim_payload(self.team1, self.future_time + timedelta(minutes=45)),
        )
        self.assertEqual(response.status_code, 200)
        self.assertEqual(Scrimmage.objects.count(), 1)

    def test_05_accept_scrimmage_requires_opponent_squad(self):
        """Server-side validation blocks accepting an open challenge without selecting a squad."""
        scrim = Scrimmage.objects.create(
            host_team=self.team1,
            scheduled_at=self.future_time,
            match_format="BO3",
            server_region="Asia Pacific",
            created_by=self.manager1,
        )
        self.client.login(username="mgr_challenger", password="TestPassword123!")
        response = self.client.post(
            reverse("scrims:scrim_accept", args=[scrim.pk]),
            {"opponent_team": ""},
        )
        self.assertEqual(response.status_code, 200)
        scrim.refresh_from_db()
        self.assertIsNone(scrim.opponent_team)
        self.assertEqual(scrim.status, "OPEN")

    def test_06_accept_scrimmage_blocks_opponent_2hour_conflict_iss01(self):
        """ISS-01 fix: Challenging team cannot accept if already booked within +/- 2 hours."""
        Scrimmage.objects.create(
            host_team=self.team2,
            scheduled_at=self.future_time,
            match_format="BO3",
            server_region="Asia Pacific",
            created_by=self.manager2,
        )
        target_scrim = Scrimmage.objects.create(
            host_team=self.team1,
            scheduled_at=self.future_time + timedelta(hours=1),
            match_format="BO3",
            server_region="Asia Pacific",
            created_by=self.manager1,
        )
        self.client.login(username="mgr_challenger", password="TestPassword123!")
        response = self.client.post(
            reverse("scrims:scrim_accept", args=[target_scrim.pk]),
            {"opponent_team": self.team2.pk},
        )
        self.assertEqual(response.status_code, 200)
        target_scrim.refresh_from_db()
        self.assertIsNone(target_scrim.opponent_team)

    def test_07_blocked_edit_or_delete_of_another_users_scrimmage(self):
        """A manager cannot edit or delete another manager's scrimmage by changing the URL ID."""
        scrim = Scrimmage.objects.create(
            host_team=self.team1,
            scheduled_at=self.future_time,
            match_format="BO3",
            server_region="Asia Pacific",
            created_by=self.manager1,
        )
        self.client.login(username="mgr_challenger", password="TestPassword123!")
        res_edit = self.client.post(
            reverse("scrims:scrim_edit", args=[scrim.pk]),
            self._scrim_payload(self.team1, self.future_time + timedelta(days=1)),
        )
        res_del = self.client.post(reverse("scrims:scrim_delete", args=[scrim.pk]))
        self.assertEqual(res_edit.status_code, 403)
        self.assertEqual(res_del.status_code, 403)
        self.assertEqual(Scrimmage.objects.count(), 1)

    def test_08_player_blocked_from_creating_team_or_scrim(self):
        """Competitive Players receive 403 Forbidden when accessing manager creation views."""
        self.client.login(username="pro_player", password="TestPassword123!")
        res_team = self.client.get(reverse("scrims:team_create"))
        res_scrim = self.client.get(reverse("scrims:scrim_create"))
        self.assertEqual(res_team.status_code, 403)
        self.assertEqual(res_scrim.status_code, 403)

    def test_09_invalid_scrimmage_id_returns_404(self):
        """Requesting a non-existent scrimmage ID returns 404 instead of an unhandled crash."""
        self.client.login(username="mgr_host", password="TestPassword123!")
        response = self.client.get(reverse("scrims:scrim_edit", args=[99999]))
        self.assertEqual(response.status_code, 404)

    def test_10_player_cannot_join_second_squad_in_same_game_and_avatar_validation(self):
        """Enforces one active squad per game title and validates avatar upload file constraints (ISS-02)."""
        m2m_name = Team._meta.many_to_many[0].name
        getattr(self.team1, m2m_name).add(self.player1)
        self.client.login(username="pro_player", password="TestPassword123!")
        response = self.client.post(
            reverse("scrims:team_join_request", args=[self.team2.pk]),
            {"message": "Roamer main"},
        )
        self.assertEqual(response.status_code, 302)
        self.assertEqual(TeamJoinRequest.objects.count(), 0)

        if "avatar" in [f.name for f in User._meta.fields]:
            profile_form_cls = next(
                (
                    cls
                    for _, cls in inspect.getmembers(account_forms, inspect.isclass)
                    if issubclass(cls, django_forms.ModelForm)
                    and "avatar" in getattr(cls.Meta, "fields", [])
                ),
                None,
            )
            if profile_form_cls is not None:
                bad_file = SimpleUploadedFile(
                    "malware.exe",
                    b"MZ\x90\x00",
                    content_type="application/x-msdownload",
                )
                form = profile_form_cls(
                    data={"username": "pro_player", "email": "pro@example.com"},
                    files={"avatar": bad_file},
                    instance=self.player1,
                )
                self.assertFalse(form.is_valid())

    def test_11_complete_scrimmage_and_record_result(self):
        """Accepted scrimmages can be marked COMPLETED with match result notes."""
        scrim = Scrimmage.objects.create(
            host_team=self.team1,
            opponent_team=self.team2,
            scheduled_at=self.future_time,
            match_format="BO3",
            server_region="Asia Pacific",
            status=Scrimmage.Status.ACCEPTED,
            created_by=self.manager1,
        )
        self.client.login(username="mgr_host", password="TestPassword123!")
        response = self.client.post(
            reverse("scrims:scrim_status", args=[scrim.pk]),
            {"status": "COMPLETED", "result_summary": "2-1 RORA"},
        )
        self.assertEqual(response.status_code, 302)
        scrim.refresh_from_db()
        self.assertEqual(scrim.status, Scrimmage.Status.COMPLETED)
        self.assertIn("2-1 RORA", scrim.notes)

    def test_12_roster_member_removal_and_filtering(self):
        """Managers can remove a roster player and filter scrims/teams by game or query."""
        self.team1.players.add(self.player1)
        self.client.login(username="mgr_host", password="TestPassword123!")
        res_remove = self.client.post(
            reverse("scrims:team_member_remove", args=[self.team1.pk, self.player1.pk])
        )
        self.assertEqual(res_remove.status_code, 302)
        self.assertFalse(self.team1.players.filter(pk=self.player1.pk).exists())

        res_filter = self.client.get(reverse("scrims:team_list"), {"game": "MLBB", "q": "RORA"})
        self.assertEqual(res_filter.status_code, 200)
        self.assertContains(res_filter, "Aurora Gaming PH")
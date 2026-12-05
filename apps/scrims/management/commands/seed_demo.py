"""Seed demo accounts, teams, scrims and a tournament. Safe to re-run."""

from datetime import timedelta

from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from apps.scrims.models import Scrimmage, Team, Tournament

User = get_user_model()

# Test passwords only. These accounts exist for demonstration and grading.
DEMO_PASSWORD = "ScrimDemo2026!"

DEMO_ACCOUNTS = [
    {
        "username": "demo_admin",
        "email": "demo_admin@scrimsync.test",
        "role": User.Role.ADMIN,
        "in_game_name": "DemoAdmin",
        "is_staff": True,
    },
    {
        "username": "demo_manager",
        "email": "demo_manager@scrimsync.test",
        "role": User.Role.TEAM_MANAGER,
        "in_game_name": "DemoManager",
    },
    {
        "username": "demo_manager2",
        "email": "demo_manager2@scrimsync.test",
        "role": User.Role.TEAM_MANAGER,
        "in_game_name": "DemoManagerTwo",
    },
    {
        "username": "demo_player",
        "email": "demo_player@scrimsync.test",
        "role": User.Role.PLAYER,
        "in_game_name": "DemoPlayer",
        "discord_tag": "demo_player#0001",
    },
    {
        "username": "demo_organizer",
        "email": "demo_organizer@scrimsync.test",
        "role": User.Role.ORGANIZER,
        "in_game_name": "DemoOrganizer",
    },
]

# Marker stored in Scrimmage.notes so the seed can find and update its own rows.
SEED_MARKER = "[seed-demo]"


class Command(BaseCommand):
    help = "Create demo accounts (one per role) and sample teams, scrims and a tournament."

    @transaction.atomic
    def handle(self, *args, **options):
        accounts = {}
        for spec in DEMO_ACCOUNTS:
            fields = dict(spec)
            username = fields.pop("username")
            fields.setdefault("is_staff", False)
            user, _ = User.objects.update_or_create(
                username=username,
                defaults={**fields, "is_active": True},
            )
            user.set_password(DEMO_PASSWORD)
            user.save()
            accounts[username] = user
            self.stdout.write(f"Account ready: {username} ({user.role})")

        host_team, _ = Team.objects.update_or_create(
            name="Elarcosa Esports",
            defaults={
                "tag": "ELA",
                "game_title": Team.GameTitle.MLBB,
                "skill_tier": Team.SkillTier.COLLEGIATE,
                "manager": accounts["demo_manager"],
                "description": "Demo team for the hosting manager.",
            },
        )
        host_team.players.set([accounts["demo_player"]])

        rival_team, _ = Team.objects.update_or_create(
            name="Rival Squad",
            defaults={
                "tag": "RVL",
                "game_title": Team.GameTitle.MLBB,
                "skill_tier": Team.SkillTier.COLLEGIATE,
                "manager": accounts["demo_manager2"],
                "description": "Demo challenger team for the second manager.",
            },
        )

        now = timezone.now()
        self._seed_scrim(
            key="open-challenge",
            host_team=host_team,
            opponent_team=None,
            created_by=accounts["demo_manager"],
            scheduled_at=now + timedelta(days=3),
            status=Scrimmage.Status.OPEN,
            notes=f"{SEED_MARKER} Open challenge posted by Elarcosa Esports.",
        )
        self._seed_scrim(
            key="accepted",
            host_team=host_team,
            opponent_team=rival_team,
            created_by=accounts["demo_manager"],
            scheduled_at=now + timedelta(days=5),
            status=Scrimmage.Status.ACCEPTED,
            notes=f"{SEED_MARKER} Confirmed scrim against Rival Squad.",
        )
        self._seed_scrim(
            key="completed",
            host_team=rival_team,
            opponent_team=host_team,
            created_by=accounts["demo_manager2"],
            scheduled_at=now - timedelta(days=7),
            status=Scrimmage.Status.COMPLETED,
            notes=f"{SEED_MARKER} Finished scrim, kept for history.",
        )

        tournament, _ = Tournament.objects.update_or_create(
            name="ScrimSync Demo Cup",
            defaults={
                "game_title": Team.GameTitle.MLBB,
                "organizer": accounts["demo_organizer"],
                "max_teams": 8,
                "status": Tournament.Status.OPEN,
                "start_date": now + timedelta(days=14),
                "description": "Demo tournament created by the seed command.",
            },
        )
        tournament.teams.set([host_team, rival_team])

        self.stdout.write(self.style.SUCCESS(
            f"Seed complete. Demo password for all demo accounts: {DEMO_PASSWORD}"
        ))

    def _seed_scrim(self, *, key, host_team, opponent_team, created_by, scheduled_at, status, notes):
        scrim = Scrimmage.objects.filter(notes=notes).first() or Scrimmage(notes=notes)
        scrim.host_team = host_team
        scrim.opponent_team = opponent_team
        scrim.created_by = created_by
        scrim.scheduled_at = scheduled_at
        scrim.status = status
        scrim.match_format = Scrimmage.MatchFormat.BO3
        scrim.server_region = "SEA - Singapore"
        scrim.save()
        self.stdout.write(f"Scrim ready: {key} ({status})")
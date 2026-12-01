from django.conf import settings
from django.core.exceptions import ValidationError
from django.db import models


class Team(models.Model):
    class GameTitle(models.TextChoices):
        MLBB = "MLBB", "Mobile Legends: Bang Bang"
        VALORANT = "VALORANT", "Valorant"
        DOTA2 = "DOTA2", "Dota 2"
        LOL = "LOL", "League of Legends"
        CODM = "CODM", "Call of Duty: Mobile"
        OTHER = "OTHER", "Other"

    class SkillTier(models.TextChoices):
        OPEN = "OPEN", "Open / Amateur"
        COLLEGIATE = "COLLEGIATE", "Collegiate"
        SEMI_PRO = "SEMI_PRO", "Semi-Pro"
        PRO = "PRO", "Professional"

    name = models.CharField(max_length=100, unique=True)
    tag = models.CharField(max_length=12)
    game_title = models.CharField(max_length=20, choices=GameTitle.choices, default=GameTitle.MLBB)
    skill_tier = models.CharField(max_length=20, choices=SkillTier.choices, default=SkillTier.OPEN)
    manager = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="managed_teams",
    )
    players = models.ManyToManyField(
        settings.AUTH_USER_MODEL,
        related_name="teams",
        blank=True,
    )
    description = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]

    def __str__(self):
        return f"[{self.tag}] {self.name}"


class TeamJoinRequest(models.Model):
    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        ACCEPTED = "ACCEPTED", "Accepted"
        REJECTED = "REJECTED", "Rejected"

    team = models.ForeignKey(Team, on_delete=models.CASCADE, related_name="join_requests")
    player = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="team_join_requests",
    )
    message = models.CharField(max_length=255, blank=True)
    status = models.CharField(max_length=15, choices=Status.choices, default=Status.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.player} -> {self.team} ({self.status})"


class Tournament(models.Model):
    class Status(models.TextChoices):
        OPEN = "OPEN", "Registration Open"
        ONGOING = "ONGOING", "Ongoing"
        COMPLETED = "COMPLETED", "Completed"

    name = models.CharField(max_length=120)
    game_title = models.CharField(max_length=20, choices=Team.GameTitle.choices, default=Team.GameTitle.MLBB)
    organizer = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="organized_tournaments",
    )
    teams = models.ManyToManyField(Team, related_name="tournaments", blank=True)
    status = models.CharField(max_length=15, choices=Status.choices, default=Status.OPEN)
    start_date = models.DateTimeField()
    description = models.TextField(blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-start_date"]

    def __str__(self):
        return f"{self.name} ({self.get_game_title_display()})"


class Scrimmage(models.Model):
    class MatchFormat(models.TextChoices):
        BO1 = "BO1", "Best of 1"
        BO3 = "BO3", "Best of 3"
        BO5 = "BO5", "Best of 5"

    class Status(models.TextChoices):
        OPEN = "OPEN", "Open Challenge"
        ACCEPTED = "ACCEPTED", "Accepted / Confirmed"
        COMPLETED = "COMPLETED", "Completed"
        CANCELLED = "CANCELLED", "Cancelled"

    tournament = models.ForeignKey(
        Tournament,
        on_delete=models.CASCADE,
        related_name="matches",
        null=True,
        blank=True,
    )
    host_team = models.ForeignKey(
        Team,
        on_delete=models.CASCADE,
        related_name="hosted_scrimmages",
    )
    opponent_team = models.ForeignKey(
        Team,
        on_delete=models.SET_NULL,
        related_name="accepted_scrimmages",
        null=True,
        blank=True,
    )
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.CASCADE,
        related_name="created_scrimmages",
    )
    match_format = models.CharField(max_length=10, choices=MatchFormat.choices, default=MatchFormat.BO3)
    scheduled_at = models.DateTimeField()
    server_region = models.CharField(max_length=60, default="SEA - Singapore")
    notes = models.TextField(blank=True)
    status = models.CharField(max_length=15, choices=Status.choices, default=Status.OPEN)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["scheduled_at"]

    def clean(self):
        if self.opponent_team and self.opponent_team == self.host_team:
            raise ValidationError("A team cannot scrimmage against itself.")

    def __str__(self):
        opp = self.opponent_team.tag if self.opponent_team else "OPEN"
        return f"{self.host_team.tag} vs {opp} ({self.scheduled_at:%Y-%m-%d %H:%M})"
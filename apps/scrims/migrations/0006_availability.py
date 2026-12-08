import django.db.models.deletion
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("scrims", "0005_notification"),
    ]

    operations = [
        migrations.CreateModel(
            name="Availability",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True,
                        primary_key=True,
                        serialize=False,
                        verbose_name="ID",
                    ),
                ),
                ("available_date", models.DateField()),
                ("time_slot", models.TimeField()),
                ("created_at", models.DateTimeField(auto_now_add=True)),
                (
                    "team",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.CASCADE,
                        related_name="availabilities",
                        to="scrims.team",
                    ),
                ),
            ],
            options={
                "ordering": ["available_date", "time_slot"],
                "constraints": [
                    models.UniqueConstraint(
                        fields=("team", "available_date", "time_slot"),
                        name="unique_team_availability_slot",
                    )
                ],
            },
        ),
    ]
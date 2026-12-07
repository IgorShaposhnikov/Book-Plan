import django.db.models.deletion
import django.utils.timezone
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("bookings", "0009_resource_activation_log"),
    ]

    operations = [
        migrations.CreateModel(
            name="AvailabilityRule",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("created_at", models.DateTimeField(db_index=True, default=django.utils.timezone.now)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("weekday", models.PositiveSmallIntegerField(choices=[(0, "Понедельник"), (1, "Вторник"), (2, "Среда"), (3, "Четверг"), (4, "Пятница"), (5, "Суббота"), (6, "Воскресенье")])),
                ("start_time", models.TimeField()),
                ("end_time", models.TimeField()),
                ("resource", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="availability_rules", to="bookings.resource")),
            ],
            options={
                "ordering": ("weekday", "start_time", "end_time", "pk"),
                "constraints": [
                    models.CheckConstraint(condition=models.Q(weekday__in=[0, 1, 2, 3, 4, 5, 6]), name="availability_weekday_valid"),
                    models.CheckConstraint(condition=models.Q(end_time__gt=models.F("start_time")), name="availability_end_after_start"),
                    models.UniqueConstraint(fields=("resource", "weekday", "start_time", "end_time"), name="availability_rule_unique"),
                ],
            },
        ),
        migrations.CreateModel(
            name="BlockedInterval",
            fields=[
                ("id", models.BigAutoField(auto_created=True, primary_key=True, serialize=False, verbose_name="ID")),
                ("created_at", models.DateTimeField(db_index=True, default=django.utils.timezone.now)),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("start_at", models.DateTimeField()),
                ("end_at", models.DateTimeField()),
                ("reason", models.TextField(blank=True, default="")),
                ("resource", models.ForeignKey(on_delete=django.db.models.deletion.CASCADE, related_name="blocked_intervals", to="bookings.resource")),
            ],
            options={
                "ordering": ("start_at", "end_at", "pk"),
                "constraints": [
                    models.CheckConstraint(condition=models.Q(end_at__gt=models.F("start_at")), name="blocked_interval_end_after_start"),
                ],
                "indexes": [models.Index(fields=["resource", "start_at"], name="blocked_resource_start_idx")],
            },
        ),
    ]

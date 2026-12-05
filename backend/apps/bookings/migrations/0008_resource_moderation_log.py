import django.db.models.deletion
import django.utils.timezone
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("bookings", "0007_reference_constraints"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.CreateModel(
            name="ResourceModerationLog",
            fields=[
                (
                    "id",
                    models.BigAutoField(
                        auto_created=True, primary_key=True, serialize=False, verbose_name="ID"
                    ),
                ),
                (
                    "created_at",
                    models.DateTimeField(db_index=True, default=django.utils.timezone.now),
                ),
                ("updated_at", models.DateTimeField(auto_now=True)),
                ("resource_id", models.PositiveBigIntegerField()),
                (
                    "previous_status",
                    models.CharField(
                        choices=[
                            ("PENDING", "На модерации"),
                            ("APPROVED", "Одобрено"),
                            ("REJECTED", "Отклонено"),
                            ("HIDDEN", "Скрыто"),
                        ],
                        max_length=16,
                    ),
                ),
                (
                    "moderation_status",
                    models.CharField(
                        choices=[
                            ("PENDING", "На модерации"),
                            ("APPROVED", "Одобрено"),
                            ("REJECTED", "Отклонено"),
                            ("HIDDEN", "Скрыто"),
                        ],
                        max_length=16,
                    ),
                ),
                ("rejection_reason", models.TextField(blank=True, default="")),
                (
                    "actor",
                    models.ForeignKey(
                        on_delete=django.db.models.deletion.PROTECT,
                        related_name="listing_moderation_actions",
                        to=settings.AUTH_USER_MODEL,
                    ),
                ),
            ],
            options={
                "ordering": ("created_at", "pk"),
                "indexes": [
                    models.Index(
                        fields=["resource_id", "created_at"], name="resource_mod_log_resource_idx"
                    )
                ],
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(
                            ("previous_status__in", ["PENDING", "APPROVED", "REJECTED", "HIDDEN"])
                        ),
                        name="resource_moderation_log_previous_status_valid",
                    ),
                    models.CheckConstraint(
                        condition=models.Q(
                            ("moderation_status__in", ["APPROVED", "REJECTED", "HIDDEN"])
                        ),
                        name="resource_moderation_log_status_valid",
                    ),
                ],
            },
        ),
    ]

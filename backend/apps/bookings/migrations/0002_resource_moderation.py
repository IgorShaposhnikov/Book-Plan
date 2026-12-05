import django.db.models.deletion
from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("bookings", "0001_initial"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name="resource",
            name="moderated_at",
            field=models.DateTimeField(blank=True, null=True),
        ),
        migrations.AddField(
            model_name="resource",
            name="moderated_by",
            field=models.ForeignKey(
                blank=True,
                limit_choices_to={"role": "ADMIN"},
                null=True,
                on_delete=django.db.models.deletion.PROTECT,
                related_name="moderated_resources",
                to=settings.AUTH_USER_MODEL,
            ),
        ),
        migrations.AddField(
            model_name="resource",
            name="moderation_status",
            field=models.CharField(
                choices=[
                    ("PENDING", "На модерации"),
                    ("APPROVED", "Одобрено"),
                    ("REJECTED", "Отклонено"),
                    ("HIDDEN", "Скрыто"),
                ],
                default="PENDING",
                max_length=16,
            ),
        ),
        migrations.AddField(
            model_name="resource",
            name="rejection_reason",
            field=models.TextField(blank=True, default=""),
        ),
        migrations.AddConstraint(
            model_name="resource",
            constraint=models.CheckConstraint(
                condition=models.Q(moderation_status__in=["PENDING", "APPROVED", "REJECTED", "HIDDEN"]),
                name="resource_moderation_status_valid",
            ),
        ),
        migrations.AddConstraint(
            model_name="resource",
            constraint=models.CheckConstraint(
                condition=(
                    models.Q(moderation_status="REJECTED", rejection_reason__regex=r"\S")
                    | (~models.Q(moderation_status="REJECTED") & models.Q(rejection_reason=""))
                ),
                name="resource_rejection_reason_valid",
            ),
        ),
        migrations.AddConstraint(
            model_name="resource",
            constraint=models.CheckConstraint(
                condition=(
                    models.Q(
                        moderation_status="PENDING",
                        moderated_at__isnull=True,
                        moderated_by__isnull=True,
                    )
                    | (
                        ~models.Q(moderation_status="PENDING")
                        & models.Q(moderated_at__isnull=False, moderated_by__isnull=False)
                    )
                    | models.Q(
                        moderation_status__in=["APPROVED", "HIDDEN"],
                        moderated_at__isnull=True,
                        moderated_by__isnull=True,
                    )
                ),
                name="resource_moderation_details_valid",
            ),
        ),
    ]

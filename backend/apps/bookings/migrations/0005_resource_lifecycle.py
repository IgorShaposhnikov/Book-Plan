from django.conf import settings
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("bookings", "0004_category_schema"),
        migrations.swappable_dependency(settings.AUTH_USER_MODEL),
    ]

    operations = [
        migrations.AddField(
            model_name="resource",
            name="status",
            field=models.CharField(
                choices=[("ACTIVE", "Действующее"), ("ARCHIVED", "Архивное")],
                default="ACTIVE",
                max_length=16,
            ),
        ),
        migrations.AddConstraint(
            model_name="resource",
            constraint=models.CheckConstraint(
                condition=models.Q(("status__in", ["ACTIVE", "ARCHIVED"])),
                name="resource_status_valid",
            ),
        ),
    ]

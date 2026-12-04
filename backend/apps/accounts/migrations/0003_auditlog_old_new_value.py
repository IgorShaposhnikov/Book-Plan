from django.db import migrations, models


class Migration(migrations.Migration):
    dependencies = [
        ("accounts", "0002_auditlog"),
    ]

    operations = [
        migrations.RemoveConstraint(
            model_name="auditlog",
            name="audit_action_valid",
        ),
        migrations.AddField(
            model_name="auditlog",
            name="new_value",
            field=models.CharField(blank=True, max_length=32),
        ),
        migrations.AddField(
            model_name="auditlog",
            name="old_value",
            field=models.CharField(blank=True, max_length=32),
        ),
        migrations.AlterField(
            model_name="auditlog",
            name="action",
            field=models.CharField(
                choices=[
                    ("CHANGE_ROLE", "Роль пользователя изменена"),
                    ("USER_BLOCKED", "Пользователь заблокирован"),
                    ("USER_UNBLOCKED", "Пользователь разблокирован"),
                ],
                max_length=32,
            ),
        ),
        migrations.AddConstraint(
            model_name="auditlog",
            constraint=models.CheckConstraint(
                condition=models.Q(
                    ("action__in", ["CHANGE_ROLE", "USER_BLOCKED", "USER_UNBLOCKED"])
                ),
                name="audit_action_valid",
            ),
        ),
    ]

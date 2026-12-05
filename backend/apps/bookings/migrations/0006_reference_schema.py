import django.utils.timezone
from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("bookings", "0005_resource_lifecycle"),
    ]

    operations = [
        migrations.CreateModel(
            name="Reference",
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
                ("type", models.CharField(db_index=True, max_length=64)),
                ("value", models.CharField(max_length=255)),
                ("is_active", models.BooleanField(default=True)),
            ],
            options={
                "ordering": ("type", "value", "pk"),
                "constraints": [
                    models.CheckConstraint(
                        condition=models.Q(("type__regex", "\\S")), name="reference_type_not_blank"
                    ),
                    models.CheckConstraint(
                        condition=models.Q(("value__regex", "\\S")),
                        name="reference_value_not_blank",
                    ),
                ],
            },
        ),
        migrations.AddField(
            model_name="resource",
            name="references",
            field=models.ManyToManyField(
                blank=True, related_name="resources", to="bookings.reference"
            ),
        ),
    ]

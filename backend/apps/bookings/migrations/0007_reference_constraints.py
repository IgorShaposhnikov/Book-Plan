from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ("bookings", "0006_reference_schema"),
    ]

    operations = [
        migrations.AlterField(
            model_name="reference",
            name="type",
            field=models.CharField(
                choices=[
                    ("location_type", "Тип помещения"),
                    ("equipment_unit", "Единица оборудования"),
                ],
                db_index=True,
                max_length=64,
            ),
        ),
        migrations.AddConstraint(
            model_name="reference",
            constraint=models.UniqueConstraint(
                fields=("type", "value"), name="reference_type_value_unique"
            ),
        ),
        migrations.AddConstraint(
            model_name="reference",
            constraint=models.CheckConstraint(
                condition=models.Q(type__in=["location_type", "equipment_unit"]),
                name="reference_type_valid",
            ),
        ),
    ]

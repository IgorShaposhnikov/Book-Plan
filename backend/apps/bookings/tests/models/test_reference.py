import pytest
from django.db import IntegrityError, transaction

from apps.bookings.models import Reference, ReferenceType

pytestmark = pytest.mark.django_db


def test_database_rejects_duplicate_reference() -> None:
    """Функция, проверяющая уникальность типа и значения при обходе валидации модели"""

    fields = {"type": ReferenceType.LOCATION_TYPE, "value": "Room"}
    Reference.objects.create(**fields)

    with pytest.raises(IntegrityError) as error:
        with transaction.atomic():
            Reference.objects.create(**fields)

    assert error.value.__cause__.diag.constraint_name == "reference_type_value_unique"
    assert Reference.objects.count() == 1


def test_database_rejects_unknown_reference_type() -> None:
    """Функция, проверяющая ограничение допустимых типов на уровне базы данных"""

    with pytest.raises(IntegrityError) as error:
        with transaction.atomic():
            Reference.objects.create(type="location_typo", value="Room")

    assert error.value.__cause__.diag.constraint_name == "reference_type_valid"
    assert not Reference.objects.exists()

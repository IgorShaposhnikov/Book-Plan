import pytest

from apps.bookings.models import Reference
from apps.bookings.selectors import reference_list

pytestmark = pytest.mark.django_db


def test_reference_selector_filters_and_orders() -> None:
    """Функция, проверяющая фильтрацию справочников без HTTP"""

    first = Reference.objects.create(type="location_type", value="A")
    second = Reference.objects.create(type="location_type", value="B")
    Reference.objects.create(type="equipment_unit", value="C")

    values = reference_list(reference_type="location_type")

    assert list(values) == [first, second]

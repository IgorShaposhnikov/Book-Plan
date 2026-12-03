import pytest

from apps.bookings.models import Category
from apps.bookings.selectors import category_list

pytestmark = pytest.mark.django_db


def test_category_selector_filters_and_orders() -> None:
    """Функция, проверяющая выборку категорий без HTTP"""

    first = Category.objects.create(name="Room A", slug="room-a")
    second = Category.objects.create(name="Room B", slug="room-b")
    Category.objects.create(name="Table", slug="table")

    results = category_list(search="ROOM")

    assert list(results) == [first, second]

import pytest

from apps.bookings.selectors import resource_get

pytestmark = pytest.mark.django_db


def test_resource_get_returns_listing_by_id(listing_factory):
    """Функция, проверяющая получение объявления по идентификатору"""

    listing = listing_factory()

    assert resource_get(resource_id=listing.pk) == listing


def test_resource_get_returns_none_for_unknown_id():
    """Функция, проверяющая отсутствие объявления с неизвестным идентификатором"""

    assert resource_get(resource_id=999999) is None

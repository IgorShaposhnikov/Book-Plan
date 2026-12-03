from collections.abc import Callable
from datetime import timedelta

import pytest
from django.utils import timezone

from apps.accounts.models import Role, User
from apps.bookings.models import ModerationStatus, Resource, ResourceKind, ResourceStatus
from apps.bookings.selectors import resource_list

pytestmark = pytest.mark.django_db


def test_resource_list_filters(listing_factory: Callable[..., Resource]) -> None:
    """Функция, проверяющая совместную работу фильтров объявлений без HTTP"""

    provider = User.objects.create_user(username="provider", role=Role.MANAGER)
    fields = {
        "manager": provider,
        "moderation_status": ModerationStatus.APPROVED,
        "status": ResourceStatus.ARCHIVED,
    }
    matches = [listing_factory(**fields) for _ in range(3)]
    listing_factory(manager=provider)
    listing_factory(kind=ResourceKind.HOTEL_ROOM, **fields)
    listing_factory(moderation_status=ModerationStatus.APPROVED)
    listing_factory(name="Lecture hall", **fields)

    listings = resource_list(
        status=ResourceStatus.ARCHIVED,
        moderation_status=ModerationStatus.APPROVED,
        category=ResourceKind.UNIVERSITY_ROOM,
        provider=provider.pk,
        search="MEETING",
    )

    assert listings.count() == 3
    assert list(listings) == list(reversed(matches))


def test_resource_list_orders_by_creation_date_and_id(
    listing_factory: Callable[..., Resource],
) -> None:
    """Функция, проверяющая устойчивую сортировку объявлений при совпадении дат"""

    now = timezone.now()
    first = listing_factory(created_at=now)
    second = listing_factory(created_at=now)
    older = listing_factory(created_at=now - timedelta(days=1))

    listings = resource_list()

    assert list(listings) == [second, first, older]


def test_resource_list_returns_empty_queryset_for_empty_selection() -> None:
    """Функция, проверяющая пустую выборку при отсутствии объявлений"""

    listings = resource_list()

    assert list(listings) == []


def test_resource_list_returns_all_results(listing_factory: Callable[..., Resource]) -> None:
    """Функция, проверяющая отсутствие ограничений страницы в селекторе"""

    for _ in range(21):
        listing_factory()

    listings = resource_list()

    assert listings.count() == 21
    assert len(listings) == 21

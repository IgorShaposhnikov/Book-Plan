from collections.abc import Callable
from datetime import datetime

import pytest
from django.contrib.auth.models import AnonymousUser
from django.db.models import QuerySet

from apps.accounts.models import Role, User
from apps.bookings.models import Booking, Resource
from apps.bookings.selectors import provider_booking_list, provider_resource_list

pytestmark = pytest.mark.django_db


@pytest.fixture
def provider_rows(
    resource: Resource,
    client_user: User,
    listing_factory: Callable[..., Resource],
    times: tuple[datetime, datetime],
) -> dict:
    """Функция, создающая свои, чужие и неназначенные ресурсы с бронями одного клиента"""

    other_manager = User.objects.create_user(username="other_manager", role=Role.MANAGER)
    resources = [resource, listing_factory(manager=other_manager), listing_factory(manager=None)]
    bookings = [
        Booking.objects.create(
            resource=row, user=client_user, start_at=times[0], end_at=times[1], guests=1
        )
        for row in resources
    ]
    return {"resources": resources, "bookings": bookings, "other_manager": other_manager}


@pytest.mark.parametrize(
    ("selector", "entity"),
    [(provider_resource_list, "resources"), (provider_booking_list, "bookings")],
)
def test_provider_selectors_limit_manager_to_own_rows(
    selector: Callable[..., QuerySet], entity: str, resource_manager: User, provider_rows: dict
) -> None:
    """Функция, проверяющая изоляцию выборки менеджера без участия API"""

    assert list(selector(user=resource_manager)) == [provider_rows[entity][0]]


@pytest.mark.parametrize(
    ("selector", "entity"),
    [(provider_resource_list, "resources"), (provider_booking_list, "bookings")],
)
@pytest.mark.parametrize(
    "identity", ["anonymous", "client", "inactive_manager", "inactive_admin", "admin"]
)
def test_provider_selectors_check_identity_and_role(
    selector: Callable[..., QuerySet], entity: str, identity: str, provider_rows: dict
) -> None:
    """Функция, проверяющая пустую выдачу для запрещённых ролей и полный доступ администратора"""

    user = AnonymousUser()
    if identity != "anonymous":
        role = (
            Role.CLIENT
            if identity == "client"
            else (Role.ADMIN if identity.endswith("admin") else Role.MANAGER)
        )
        user = User.objects.create_user(
            username=f"selector_{identity}",
            role=role,
            is_active=not identity.startswith("inactive"),
        )

    rows = selector(user=user)

    expected_ids = {row.pk for row in provider_rows[entity]} if identity == "admin" else set()
    assert set(rows.values_list("pk", flat=True)) == expected_ids


def test_booking_selector_ignores_foreign_provider_for_manager(
    resource_manager: User, provider_rows: dict
) -> None:
    """Функция, проверяющая невозможность подменить менеджера аргументом фильтра"""

    bookings = provider_booking_list(
        user=resource_manager, provider_id=provider_rows["other_manager"].pk
    )

    assert list(bookings) == [provider_rows["bookings"][0]]

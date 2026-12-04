from collections.abc import Callable
from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.bookings.models import Booking, BookingStatus, ModerationStatus, Resource

pytestmark = pytest.mark.django_db


@pytest.fixture
def admin_client() -> APIClient:
    """Функция, создающая API-клиент с правами администратора"""

    client = APIClient()
    client.force_authenticate(user=User.objects.create_user(username="admin", role=Role.ADMIN))
    return client


@pytest.fixture
def approved_listing(listing_factory: Callable[..., Resource]) -> Resource:
    """Функция, создающая активное одобренное объявление"""

    return listing_factory(moderation_status=ModerationStatus.APPROVED)


@pytest.fixture
def client_user() -> User:
    """Функция, создающая клиента, который бронирует ресурс"""

    return User.objects.create_user(username="client")


@pytest.fixture
def client_api(client_user: User) -> APIClient:
    """Функция, создающая API-клиент от имени клиента"""

    client = APIClient()
    client.force_authenticate(user=client_user)
    return client


def _set_active(admin_client: APIClient, resource: Resource, *, active: bool) -> None:
    """Функция, включающая или выключающая ресурс через API администратора"""

    action = "activate" if active else "deactivate"
    response = admin_client.post(reverse(f"admin-listing-{action}", args=[resource.pk]))
    assert response.status_code == 200, response.data


def _booking_payload(resource: Resource, *, days: int) -> dict:
    """Функция, возвращающая тело запроса на часовую бронь через указанное число дней"""

    start = (timezone.now() + timedelta(days=days)).replace(microsecond=0)
    return {
        "resource": resource.pk,
        "start_at": start.isoformat(),
        "end_at": (start + timedelta(hours=1)).isoformat(),
        "guests": 1,
    }


def test_deactivated_resource_rejects_new_booking(
    admin_client: APIClient, client_api: APIClient, approved_listing: Resource
) -> None:
    """Функция, проверяющая отказ в новой брони после деактивации ресурса"""

    resource = approved_listing
    _set_active(admin_client, resource, active=False)

    response = client_api.post("/api/v1/bookings/", _booking_payload(resource, days=2))

    assert response.status_code == 400
    assert response.data["code"] == "RESOURCE_UNAVAILABLE"
    assert not Booking.objects.exists()


def test_deactivation_keeps_existing_booking_for_client(
    admin_client: APIClient, client_api: APIClient, approved_listing: Resource
) -> None:
    """Функция, проверяющая, что бронь, сделанная до деактивации, остаётся у клиента"""

    resource = approved_listing
    created = client_api.post("/api/v1/bookings/", _booking_payload(resource, days=2))
    assert created.status_code == 201, created.data

    _set_active(admin_client, resource, active=False)

    response = client_api.get("/api/v1/bookings/")
    assert response.status_code == 200
    rows = response.data["results"] if isinstance(response.data, dict) else response.data
    assert [row["id"] for row in rows] == [created.data["id"]]
    assert Booking.objects.get().status == BookingStatus.CONFIRMED


def test_reactivated_resource_accepts_booking_again(
    admin_client: APIClient, client_api: APIClient, approved_listing: Resource
) -> None:
    """Функция, проверяющая, что после повторной активации ресурс снова можно забронировать"""

    resource = approved_listing
    _set_active(admin_client, resource, active=False)
    rejected = client_api.post("/api/v1/bookings/", _booking_payload(resource, days=2))
    assert rejected.status_code == 400

    _set_active(admin_client, resource, active=True)
    response = client_api.post("/api/v1/bookings/", _booking_payload(resource, days=2))

    assert response.status_code == 201, response.data
    assert Booking.objects.get().resource_id == resource.pk


@pytest.mark.parametrize("params", [{}, {"search": "meeting"}, {"category": "UNIVERSITY_ROOM"}])
def test_deactivated_resource_is_hidden_in_catalog_until_activated(
    admin_client: APIClient,
    client_api: APIClient,
    approved_listing: Resource,
    params: dict[str, str],
) -> None:
    """Функция, проверяющая, что каталог, поиск и фильтр не возвращают неактивный ресурс"""

    url = reverse("catalog-listing-list")
    assert client_api.get(url, params).data["count"] == 1

    _set_active(admin_client, approved_listing, active=False)
    hidden = client_api.get(url, params)
    assert hidden.status_code == 200
    assert hidden.data["results"] == []

    _set_active(admin_client, approved_listing, active=True)
    visible = client_api.get(url, params)
    assert [row["id"] for row in visible.data["results"]] == [approved_listing.pk]


def test_provider_sees_own_deactivated_resource_marked_inactive(
    admin_client: APIClient, listing_factory: Callable[..., Resource]
) -> None:
    """Функция, проверяющая, что поставщик видит свой неактивный ресурс с отметкой"""

    provider = User.objects.create_user(username="provider", role=Role.MANAGER)
    resource = listing_factory(manager=provider, moderation_status=ModerationStatus.APPROVED)
    _set_active(admin_client, resource, active=False)
    provider_api = APIClient()
    provider_api.force_authenticate(user=provider)

    response = provider_api.get(reverse("provider-listing-list"))

    assert response.status_code == 200
    assert [(row["id"], row["is_active"]) for row in response.data["results"]] == [
        (resource.pk, False)
    ]


def test_admin_list_shows_active_and_deactivated_resources(
    admin_client: APIClient, listing_factory: Callable[..., Resource]
) -> None:
    """Функция, проверяющая, что администратор видит ресурсы независимо от активности"""

    active, inactive = listing_factory(), listing_factory()
    _set_active(admin_client, inactive, active=False)

    response = admin_client.get(reverse("admin-listing-list"))

    assert response.status_code == 200
    assert {row["id"] for row in response.data["results"]} == {active.pk, inactive.pk}

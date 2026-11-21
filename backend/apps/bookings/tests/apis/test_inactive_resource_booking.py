from datetime import timedelta

import pytest
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.bookings.models import Booking, BookingStatus, Resource

pytestmark = pytest.mark.django_db


@pytest.fixture
def admin_client() -> APIClient:
    """Функция, создающая API-клиент с правами администратора"""

    client = APIClient()
    client.force_authenticate(user=User.objects.create_user(username="admin", role=Role.ADMIN))
    return client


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
    admin_client: APIClient, client_api: APIClient, listing_factory
) -> None:
    """Функция, проверяющая отказ в новой брони после деактивации ресурса"""

    resource = listing_factory()
    _set_active(admin_client, resource, active=False)

    response = client_api.post("/api/v1/bookings/", _booking_payload(resource, days=2))

    assert response.status_code == 400
    assert response.data["code"] == "RESOURCE_UNAVAILABLE"
    assert not Booking.objects.exists()


def test_deactivation_keeps_existing_booking_for_client(
    admin_client: APIClient, client_api: APIClient, listing_factory
) -> None:
    """Функция, проверяющая, что бронь, сделанная до деактивации, остаётся у клиента"""

    resource = listing_factory()
    created = client_api.post("/api/v1/bookings/", _booking_payload(resource, days=2))
    assert created.status_code == 201, created.data

    _set_active(admin_client, resource, active=False)

    response = client_api.get("/api/v1/bookings/")
    assert response.status_code == 200
    rows = response.data["results"] if isinstance(response.data, dict) else response.data
    assert [row["id"] for row in rows] == [created.data["id"]]
    assert Booking.objects.get().status == BookingStatus.CONFIRMED


def test_reactivated_resource_accepts_booking_again(
    admin_client: APIClient, client_api: APIClient, listing_factory
) -> None:
    """Функция, проверяющая, что после повторной активации ресурс снова можно забронировать"""

    resource = listing_factory()
    _set_active(admin_client, resource, active=False)
    rejected = client_api.post("/api/v1/bookings/", _booking_payload(resource, days=2))
    assert rejected.status_code == 400

    _set_active(admin_client, resource, active=True)
    response = client_api.post("/api/v1/bookings/", _booking_payload(resource, days=2))

    assert response.status_code == 201, response.data
    assert Booking.objects.get().resource_id == resource.pk

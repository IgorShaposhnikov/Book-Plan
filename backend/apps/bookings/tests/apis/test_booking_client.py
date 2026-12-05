from datetime import datetime, timedelta

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.bookings.models import Booking, BookingStatus, Resource

pytestmark = pytest.mark.django_db


@pytest.fixture
def api(user: User) -> APIClient:
    """Функция, создающая клиент API, аутентифицированный как владелец броней"""

    client = APIClient()
    client.force_authenticate(user=user)
    return client


def payload(resource: Resource, times: tuple[datetime, datetime], **changes: object) -> dict:
    """Функция, собирающая тело запроса на создание брони с возможностью подмены полей"""

    start, end = times
    data = {
        "resource": resource.pk,
        "start_at": start.isoformat(),
        "end_at": end.isoformat(),
        "guests": 2,
    }
    data.update(changes)
    return data


def test_create_booking(api, user, resource, times):
    """Функция, проверяющая создание подтверждённой брони для текущего клиента"""

    response = api.post("/api/v1/bookings/", payload(resource, times), format="json")

    assert response.status_code == 201, response.data
    booking = Booking.objects.get(pk=response.data["id"])
    assert booking.user_id == user.pk
    assert booking.resource_id == resource.pk
    assert booking.status == BookingStatus.CONFIRMED
    assert response.data["status"] == BookingStatus.CONFIRMED
    assert response.data["resource_name"] == "Аудитория 101"


def test_requires_authentication(resource, times):
    """Функция, проверяющая отказ анонимному пользователю в списке и создании броней"""

    response = APIClient().get("/api/v1/bookings/")
    assert response.status_code in (401, 403)
    assert response.data["code"] == "UNAUTHORIZED"

    response = APIClient().post("/api/v1/bookings/", payload(resource, times), format="json")
    assert response.status_code in (401, 403)
    assert set(response.data) == {"code", "message", "details"}


def test_list_and_details_are_only_for_owner(api, user, other_user, resource, times):
    """Функция, проверяющая, что список и карточка показывают только брони владельца"""

    start, end = times
    own = Booking.objects.create(resource=resource, user=user, start_at=start, end_at=end, guests=2)
    foreign = Booking.objects.create(
        resource=resource,
        user=other_user,
        start_at=start + timedelta(hours=2),
        end_at=end + timedelta(hours=2),
        guests=1,
    )

    listed = api.get("/api/v1/bookings/")
    assert listed.status_code == 200
    assert [row["id"] for row in listed.data] == [own.pk]
    assert api.get(f"/api/v1/bookings/{own.pk}/").status_code == 200

    denied = api.get(f"/api/v1/bookings/{foreign.pk}/")
    assert denied.status_code == 404
    assert denied.data["code"] == "NOT_FOUND"


def test_overlap_rejected_but_adjacent_time_allowed(api, resource, times):
    """Функция, проверяющая отказ при пересечении и успех для смежного периода"""

    start, end = times
    assert api.post("/api/v1/bookings/", payload(resource, times), format="json").status_code == 201

    conflicting = api.post(
        "/api/v1/bookings/",
        payload(
            resource,
            times,
            start_at=(start + timedelta(minutes=30)).isoformat(),
            end_at=(end + timedelta(minutes=30)).isoformat(),
        ),
        format="json",
    )
    assert conflicting.status_code == 409
    assert conflicting.data["code"] == "BOOKING_CONFLICT"

    adjacent = api.post(
        "/api/v1/bookings/",
        payload(
            resource, times, start_at=end.isoformat(), end_at=(end + timedelta(hours=1)).isoformat()
        ),
        format="json",
    )
    assert adjacent.status_code == 201


@pytest.mark.parametrize(
    "method, path",
    [
        ("get", "/api/v1/bookings/abc/"),
        ("post", "/api/v1/bookings/abc/cancel/"),
        ("get", "/api/v1/bookings/9223372036854775808/"),
        ("post", "/api/v1/bookings/9223372036854775808/cancel/"),
        ("get", "/api/v1/bookings/0/"),
    ],
)
def test_invalid_booking_id_returns_not_found(api, method, path):
    """Функция, проверяющая ответ 404 для некорректного идентификатора брони"""

    response = getattr(api, method)(path)
    assert response.status_code == 404
    assert response.data["code"] == "NOT_FOUND"


def test_cancel_frees_interval_and_second_cancel_fails(api, resource, times):
    """Функция, проверяющая освобождение периода после отмены и отказ при повторной отмене"""

    created = api.post("/api/v1/bookings/", payload(resource, times), format="json")
    booking_id = created.data["id"]

    cancelled = api.post(f"/api/v1/bookings/{booking_id}/cancel/")
    assert cancelled.status_code == 200
    assert cancelled.data["status"] == BookingStatus.CANCELLED

    second = api.post(f"/api/v1/bookings/{booking_id}/cancel/")
    assert second.status_code == 409
    assert second.data["code"] == "ALREADY_CANCELLED"

    assert api.post("/api/v1/bookings/", payload(resource, times), format="json").status_code == 201


def test_cannot_cancel_other_users_booking(api, other_user, resource, times):
    """Функция, проверяющая, что чужую бронь отменить нельзя"""

    start, end = times
    foreign = Booking.objects.create(
        resource=resource, user=other_user, start_at=start, end_at=end, guests=1
    )
    response = api.post(f"/api/v1/bookings/{foreign.pk}/cancel/")
    assert response.status_code == 404
    foreign.refresh_from_db()
    assert foreign.status == BookingStatus.CONFIRMED


def test_validation_of_dates_guests_and_capacity(api, resource, times):
    """Функция, проверяющая ошибки периода, числа гостей и вместимости в едином формате"""

    start, end = times
    examples = [
        (payload(resource, times, end_at=start.isoformat()), "VALIDATION_ERROR"),
        (payload(resource, times, guests=0), "VALIDATION_ERROR"),
        (payload(resource, times, guests=5), "CAPACITY_EXCEEDED"),
        (
            payload(
                resource,
                times,
                start_at=(start - timedelta(days=3)).isoformat(),
                end_at=(end - timedelta(days=3)).isoformat(),
            ),
            "INVALID_BOOKING",
        ),
    ]
    for data, expected_code in examples:
        response = api.post("/api/v1/bookings/", data, format="json")
        assert response.status_code == 400, response.data
        assert set(response.data) == {"code", "message", "details"}
        assert response.data["code"] == expected_code
    assert Booking.objects.count() == 0


def test_inactive_resource_rejected(api, resource, times):
    """Функция, проверяющая отказ в брони неактивного ресурса"""

    resource.is_active = False
    resource.save(update_fields=["is_active"])
    response = api.post("/api/v1/bookings/", payload(resource, times), format="json")
    assert response.status_code == 400
    assert response.data["code"] == "RESOURCE_UNAVAILABLE"


def test_past_booking_has_effective_completed_status(api, user, resource):
    """Функция, проверяющая фактический статус завершённой брони без изменения записи в базе"""

    end = timezone.now() - timedelta(hours=1)
    booking = Booking.objects.create(
        user=user,
        resource=resource,
        start_at=end - timedelta(hours=1),
        end_at=end,
        guests=1,
    )

    response = api.get(f"/api/v1/bookings/{booking.pk}/")
    assert response.status_code == 200
    assert response.data["status"] == BookingStatus.COMPLETED
    booking.refresh_from_db()
    assert booking.status == BookingStatus.CONFIRMED

    cancelled = api.post(f"/api/v1/bookings/{booking.pk}/cancel/")
    assert cancelled.status_code == 409
    assert cancelled.data["code"] == "BOOKING_COMPLETED"


@pytest.mark.parametrize(
    "method, path",
    [
        ("get", "/api/v1/bookings/999999/"),
        ("post", "/api/v1/bookings/999999/cancel/"),
    ],
)
def test_missing_booking_returns_not_found(api, method, path):
    """Функция, проверяющая ответ 404 для несуществующей брони"""

    response = getattr(api, method)(path)
    assert response.status_code == 404
    assert response.data["code"] == "NOT_FOUND"


def test_cancel_requires_authentication(user, resource, times):
    """Функция, проверяющая отказ анонимному пользователю при отмене брони"""

    start, end = times
    booking = Booking.objects.create(
        user=user, resource=resource, start_at=start, end_at=end, guests=1
    )
    response = APIClient().post(f"/api/v1/bookings/{booking.pk}/cancel/")
    assert response.status_code in (401, 403)
    booking.refresh_from_db()
    assert booking.status == BookingStatus.CONFIRMED

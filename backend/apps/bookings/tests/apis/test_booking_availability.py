import queue
import threading
from datetime import datetime, time, timedelta
from time import monotonic, sleep

import pytest
from django.db import connection, transaction
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.bookings.availability_services import availability_block_create
from apps.bookings.exceptions import ResourceUnavailable
from apps.bookings.models import (
    AvailabilityRule,
    BlockedInterval,
    Booking,
    BookingStatus,
    ModerationStatus,
    Resource,
    ResourceKind,
)

from apps.bookings.services import booking_create

pytestmark = pytest.mark.django_db


@pytest.fixture
def resource() -> Resource:
    """Создаёт одобренный ресурс для проверки доступности."""

    manager = User.objects.create_user(username="manager", role=Role.MANAGER)
    return Resource.objects.create(
        name="Room 101",
        kind=ResourceKind.UNIVERSITY_ROOM,
        capacity=4,
        manager=manager,
        moderation_status=ModerationStatus.APPROVED,
    )


@pytest.fixture
def client_api() -> APIClient:
    """Возвращает авторизованного клиента бронирования."""

    client = APIClient()
    client.force_authenticate(user=User.objects.create_user(username="client"))
    return client


@pytest.fixture
def day() -> datetime:
    """Возвращает начало будущего дня в часовом поясе проекта."""

    project_timezone = timezone.get_default_timezone()
    future = timezone.localtime(timezone.now(), project_timezone) + timedelta(days=2)
    return datetime.combine(future.date(), time.min, tzinfo=project_timezone)


def _book(client: APIClient, resource: Resource, start: datetime, end: datetime):
    """Отправляет запрос на создание брони."""

    return client.post(
        reverse("booking-list"),
        {
            "resource": resource.pk,
            "start_at": start.isoformat(),
            "end_at": end.isoformat(),
            "guests": 1,
        },
        format="json",
    )


def _rule(resource: Resource, day: datetime, start: int, end: int) -> None:
    """Сохраняет рабочий интервал для дня недели."""

    AvailabilityRule.objects.create(
        resource=resource, weekday=day.weekday(), start_time=time(start), end_time=time(end)
    )


@pytest.mark.parametrize(
    ("start", "end", "expected"),
    [(9, 18, 201), (10, 11, 201), (8, 10, 400), (17, 19, 400), (18, 19, 400)],
)
def test_booking_respects_working_hours(
    client_api: APIClient, resource: Resource, day: datetime, start: int, end: int, expected: int
):
    """Бронь должна полностью помещаться в рабочие часы."""

    _rule(resource, day, 9, 18)

    response = _book(client_api, resource, day + timedelta(hours=start), day + timedelta(hours=end))

    assert response.status_code == expected, response.data
    if expected == 400:
        assert response.data["code"] == "RESOURCE_UNAVAILABLE"
        assert not Booking.objects.exists()
    else:
        assert Booking.objects.count() == 1


@pytest.mark.parametrize("adjacent", [True, False])
def test_booking_across_schedule_intervals(
    client_api: APIClient, resource: Resource, day: datetime, adjacent: bool
):
    """Соседние интервалы образуют непрерывное окно, а перерыв запрещает бронь."""

    _rule(resource, day, 9, 12)
    _rule(resource, day, 12 if adjacent else 13, 18)

    response = _book(client_api, resource, day + timedelta(hours=11), day + timedelta(hours=14))

    assert response.status_code == (201 if adjacent else 400), response.data
    if adjacent:
        assert Booking.objects.filter(resource=resource).count() == 1
    else:
        assert response.data["code"] == "RESOURCE_UNAVAILABLE"
        assert not Booking.objects.filter(resource=resource).exists()


def test_booking_on_unscheduled_day_is_rejected(
    client_api: APIClient, resource: Resource, day: datetime
):
    """При настроенном расписании день без правил недоступен."""

    _rule(resource, day + timedelta(days=1), 9, 18)

    response = _book(client_api, resource, day + timedelta(hours=10), day + timedelta(hours=11))

    assert response.status_code == 400
    assert response.data["code"] == "RESOURCE_UNAVAILABLE"


def test_booking_crossing_midnight_is_rejected(
    client_api: APIClient, resource: Resource, day: datetime
):
    """Расписание не покрывает период через полночь."""

    _rule(resource, day, 9, 23)
    _rule(resource, day + timedelta(days=1), 0, 18)

    response = _book(client_api, resource, day + timedelta(hours=22), day + timedelta(hours=25))

    assert response.status_code == 400
    assert response.data["code"] == "RESOURCE_UNAVAILABLE"


@pytest.mark.parametrize(
    ("start", "end", "expected"),
    [(9, 10, 201), (12, 13, 201), (10, 12, 400), (9, 11, 400), (11, 13, 400), (9, 13, 400)],
)
def test_booking_respects_blocked_intervals(
    client_api: APIClient, resource: Resource, day: datetime, start: int, end: int, expected: int
):
    """Пересечение с блокировкой запрещено, касание границы разрешено."""

    BlockedInterval.objects.create(
        resource=resource, start_at=day + timedelta(hours=10), end_at=day + timedelta(hours=12)
    )

    response = _book(client_api, resource, day + timedelta(hours=start), day + timedelta(hours=end))

    assert response.status_code == expected, response.data
    if expected == 400:
        assert response.data["code"] == "RESOURCE_UNAVAILABLE"
        assert not Booking.objects.exists()


def test_empty_schedule_keeps_existing_booking_behavior(
    client_api: APIClient, resource: Resource, day: datetime
):
    """Ресурс без настроенного расписания остаётся доступным для многодневной брони."""

    response = _book(client_api, resource, day + timedelta(hours=10), day + timedelta(days=2))

    assert response.status_code == 201, response.data


def test_block_created_by_manager_preserves_existing_booking(
    client_api: APIClient, resource: Resource, day: datetime
):
    """Новая блокировка сохраняет старую бронь, но запрещает новые."""

    start = day + timedelta(hours=10)
    end = day + timedelta(hours=11)
    created = _book(client_api, resource, start, end)
    assert created.status_code == 201, created.data

    manager_api = APIClient()
    manager_api.force_authenticate(user=resource.manager)
    block_end = day + timedelta(hours=12)
    blocked = manager_api.post(
        reverse("manager-resource-block-create", args=[resource.pk]),
        {"start_at": start.isoformat(), "end_at": block_end.isoformat()},
        format="json",
    )

    assert blocked.status_code == 201, blocked.data
    assert Booking.objects.get().status == BookingStatus.CONFIRMED

    rejected = _book(client_api, resource, end, block_end)
    assert rejected.status_code == 400
    assert rejected.data["code"] == "RESOURCE_UNAVAILABLE"

    delete_url = reverse("manager-resource-block-delete", args=[resource.pk, blocked.data["id"]])
    assert manager_api.delete(delete_url).status_code == 204
    assert _book(client_api, resource, end, block_end).status_code == 201


def test_schedule_is_interpreted_in_project_timezone(
    client_api: APIClient, resource: Resource, day: datetime
):
    """UTC-запрос проверяется по локальным рабочим часам, а не по часам UTC."""

    from datetime import timezone as datetime_timezone

    _rule(resource, day, 9, 10)
    start = (day + timedelta(hours=9)).astimezone(datetime_timezone.utc)
    end = (day + timedelta(hours=10)).astimezone(datetime_timezone.utc)

    assert _book(client_api, resource, start, end).status_code == 201


@pytest.mark.django_db(transaction=True)
def test_concurrent_block_prevents_booking(resource: Resource, day: datetime):
    """Бронь ожидает фиксации блокировки и затем отклоняется как недоступная."""

    user = User.objects.create_user(username="concurrent_client")
    start = day + timedelta(hours=10)
    end = day + timedelta(hours=11)
    backend_pids = queue.Queue()
    results = queue.Queue()

    def attempt_booking():
        try:
            with connection.cursor() as cursor:
                cursor.execute("SELECT pg_backend_pid()")
                backend_pids.put(cursor.fetchone()[0])

            booking_create(user=user, resource=resource, start_at=start, end_at=end, guests=1)
            results.put("created")
        except ResourceUnavailable as exc:
            results.put(exc.get_codes())
        except Exception as exc:
            results.put(exc)
        finally:
            connection.close()

    thread = threading.Thread(target=attempt_booking)
    try:
        with transaction.atomic():
            availability_block_create(
                actor=resource.manager, resource_id=resource.pk, start_at=start, end_at=end
            )
            thread.start()
            booking_pid = backend_pids.get(timeout=10)

            with connection.cursor() as cursor:
                cursor.execute("SELECT pg_backend_pid()")
                manager_pid = cursor.fetchone()[0]
                deadline = monotonic() + 10
                while True:
                    cursor.execute("SELECT pg_blocking_pids(%s)", [booking_pid])
                    if manager_pid in cursor.fetchone()[0]:
                        break
                    if monotonic() >= deadline:
                        pytest.fail("Booking did not wait for the resource lock.")
                    sleep(0.01)
    finally:
        if thread.ident is not None:
            thread.join(timeout=30)

    assert not thread.is_alive()
    assert results.get_nowait() == "RESOURCE_UNAVAILABLE"
    assert resource.blocked_intervals.count() == 1
    assert not Booking.objects.filter(resource=resource).exists()

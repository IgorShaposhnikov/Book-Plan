import queue
import threading
from datetime import datetime, timedelta

import pytest
from django.contrib.auth import get_user_model
from django.db import connection
from django.utils import timezone

from apps.accounts.models import Role, User
from apps.bookings.exceptions import BookingConflict, BookingValidationError, ResourceUnavailable
from apps.bookings.models import (
    Booking,
    BookingStatus,
    ModerationStatus,
    Resource,
    ResourceKind,
    ResourceStatus,
)
from apps.bookings.services import booking_create


@pytest.mark.django_db(transaction=True)
def test_concurrent_requests_create_one_booking(resource_manager: User) -> None:
    """Функция, проверяющая, что две одновременные брони одного периода дают ровно одну бронь"""

    resource = Resource.objects.create(
        kind=ResourceKind.UNIVERSITY_ROOM,
        name="101",
        capacity=30,
        manager=resource_manager,
        is_active=True,
        moderation_status=ModerationStatus.APPROVED,
    )
    users = [
        get_user_model().objects.create_user(username=f"client_{index}", password="password")
        for index in range(2)
    ]
    start_at = timezone.now().replace(microsecond=0) + timedelta(days=1)
    end_at = start_at + timedelta(hours=1)
    barrier = threading.Barrier(len(users))
    results = queue.Queue()

    def attempt(user):
        """Функция, создающая бронь в отдельном потоке после общего старта и сохраняющая итог"""

        try:
            barrier.wait(timeout=10)
            booking_create(user=user, resource=resource, start_at=start_at, end_at=end_at, guests=1)
            results.put("created")
        except BookingConflict:
            results.put("conflict")
        except Exception as exc:
            results.put(exc)
        finally:
            connection.close()

    threads = [threading.Thread(target=attempt, args=(user,)) for user in users]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join(timeout=30)

    assert not any(thread.is_alive() for thread in threads)
    outcomes = [results.get_nowait() for _ in range(results.qsize())]
    assert sorted(outcomes, key=str) == ["conflict", "created"]
    assert Booking.objects.filter(resource=resource, status=BookingStatus.CONFIRMED).count() == 1


@pytest.mark.django_db
def test_booking_create_saves_confirmed_booking(
    user: User, resource: Resource, times: tuple[datetime, datetime]
) -> None:
    """Функция, проверяющая создание подтверждённой брони с проверкой модели перед записью"""

    start, end = times

    booking = booking_create(user=user, resource=resource, start_at=start, end_at=end, guests=2)

    booking.refresh_from_db()
    assert booking.status == BookingStatus.CONFIRMED
    assert (booking.user_id, booking.resource_id, booking.guests) == (user.pk, resource.pk, 2)


@pytest.mark.django_db
@pytest.mark.parametrize("case", ["past_start", "invalid_interval", "no_guests", "naive_start"])
def test_booking_create_validates_without_serializer(user, resource, times, case):
    """Функция, проверяющая собственную проверку периода и числа гостей в сервисе"""

    start, end = times
    guests = 2
    if case == "past_start":
        start = timezone.now() - timedelta(hours=1)
    elif case == "invalid_interval":
        end = start
    elif case == "no_guests":
        guests = 0
    elif case == "naive_start":
        start = timezone.make_naive(start)

    with pytest.raises(BookingValidationError) as exc:
        booking_create(user=user, resource=resource, start_at=start, end_at=end, guests=guests)
    assert exc.value.get_codes() == "INVALID_BOOKING"
    assert not Booking.objects.exists()


@pytest.mark.django_db
@pytest.mark.parametrize(
    "attribute, value, exception_class, expected_code",
    [
        ("is_active", False, ResourceUnavailable, "RESOURCE_UNAVAILABLE"),
        ("status", ResourceStatus.ARCHIVED, ResourceUnavailable, "RESOURCE_UNAVAILABLE"),
        ("capacity", 1, BookingValidationError, "CAPACITY_EXCEEDED"),
    ],
)
def test_booking_create_rechecks_resource_state(
    user, resource, times, attribute, value, exception_class, expected_code
):
    """Функция, проверяющая повторную проверку состояния и вместимости ресурса в сервисе"""

    setattr(resource, attribute, value)
    resource.save(update_fields=[attribute])
    start, end = times

    with pytest.raises(exception_class) as exc:
        booking_create(user=user, resource=resource, start_at=start, end_at=end, guests=2)
    assert exc.value.get_codes() == expected_code
    assert not Booking.objects.exists()


@pytest.mark.django_db
@pytest.mark.parametrize(
    "moderation_status",
    [ModerationStatus.PENDING, ModerationStatus.REJECTED, ModerationStatus.HIDDEN],
)
def test_booking_create_rejects_resource_that_is_not_approved(
    user, resource, times, moderation_status
):
    """Функция, проверяющая отказ в брони объявления, не прошедшего модерацию"""

    moderation_details = {}
    if moderation_status == ModerationStatus.REJECTED:
        moderation_details = {
            "rejection_reason": "Incorrect address.",
            "moderated_at": timezone.now(),
            "moderated_by": User.objects.create_user(username="moderator", role=Role.ADMIN),
        }
    resource.moderation_status = moderation_status
    for field, value in moderation_details.items():
        setattr(resource, field, value)
    resource.save(update_fields=["moderation_status", *moderation_details])
    start, end = times

    with pytest.raises(ResourceUnavailable) as exc:
        booking_create(user=user, resource=resource, start_at=start, end_at=end, guests=2)
    assert exc.value.get_codes() == "RESOURCE_UNAVAILABLE"
    assert not Booking.objects.exists()


@pytest.mark.django_db
@pytest.mark.parametrize("changes", [{"is_active": False}, {"role": Role.CLIENT}])
def test_booking_create_rejects_resource_of_removed_provider(user, resource, times, changes):
    """Функция, проверяющая отказ в брони объявления удалённого из роли поставщика"""

    provider = get_user_model().objects.create_user(username="booking_provider", role=Role.MANAGER)
    resource.manager = provider
    resource.save(update_fields=["manager"])
    get_user_model().objects.filter(pk=provider.pk).update(**changes)
    start, end = times

    with pytest.raises(ResourceUnavailable):
        booking_create(user=user, resource=resource, start_at=start, end_at=end, guests=2)
    assert not Booking.objects.exists()


@pytest.mark.django_db
def test_archived_listing_cannot_receive_a_new_booking() -> None:
    """Функция, проверяющая недоступность архивного объявления для нового бронирования"""

    resource = Resource.objects.create(
        name="Room",
        kind=ResourceKind.HOTEL_ROOM,
        capacity=2,
        is_active=True,
        moderation_status=ModerationStatus.APPROVED,
        status=ResourceStatus.ARCHIVED,
    )
    user = User.objects.create_user(username="client")
    start = timezone.now() + timedelta(days=1)

    with pytest.raises(ResourceUnavailable):
        booking_create(
            user=user,
            resource=resource,
            start_at=start,
            end_at=start + timedelta(hours=1),
            guests=1,
        )
    assert not Booking.objects.exists()

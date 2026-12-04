from datetime import datetime, timedelta

import pytest
from django.utils import timezone
from rest_framework.exceptions import NotFound

from apps.accounts.models import User
from apps.bookings.exceptions import BookingConflict
from apps.bookings.models import Booking, BookingStatus, Resource
from apps.bookings.services import booking_cancel

pytestmark = pytest.mark.django_db


def test_booking_cancel_marks_booking_cancelled(
    user: User, resource: Resource, times: tuple[datetime, datetime]
) -> None:
    """Функция, проверяющая отмену действующей брони владельцем"""

    start, end = times
    booking = Booking.objects.create(
        user=user, resource=resource, start_at=start, end_at=end, guests=1
    )

    booking_cancel(user=user, booking_id=booking.pk)

    booking.refresh_from_db()
    assert booking.status == BookingStatus.CANCELLED


def test_booking_cancel_hides_foreign_booking(
    user: User, other_user: User, resource: Resource, times: tuple[datetime, datetime]
) -> None:
    """Функция, проверяющая, что чужая бронь для отмены считается несуществующей"""

    start, end = times
    booking = Booking.objects.create(
        user=other_user, resource=resource, start_at=start, end_at=end, guests=1
    )

    with pytest.raises(NotFound):
        booking_cancel(user=user, booking_id=booking.pk)
    booking.refresh_from_db()
    assert booking.status == BookingStatus.CONFIRMED


def test_booking_cancel_rejects_elapsed_booking(user: User, resource: Resource) -> None:
    """Функция, проверяющая отказ в отмене брони, период которой уже закончился"""

    end = timezone.now() - timedelta(hours=1)
    booking = Booking.objects.create(
        user=user,
        resource=resource,
        start_at=end - timedelta(hours=1),
        end_at=end,
        guests=1,
    )

    with pytest.raises(BookingConflict) as exc:
        booking_cancel(user=user, booking_id=booking.pk)

    assert exc.value.get_codes() == "BOOKING_COMPLETED"
    booking.refresh_from_db()
    assert booking.status == BookingStatus.CONFIRMED

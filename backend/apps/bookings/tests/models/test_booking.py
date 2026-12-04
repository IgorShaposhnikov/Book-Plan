from datetime import timedelta

import pytest
from django.contrib.auth import get_user_model
from django.db import IntegrityError
from django.utils import timezone

from apps.bookings.models import Booking, BookingStatus, Resource, ResourceKind


@pytest.fixture
def resource():
    """Функция, создающая ресурс для проверки ограничений таблицы броней"""

    return Resource.objects.create(kind=ResourceKind.UNIVERSITY_ROOM, name="101", capacity=30)


@pytest.fixture
def user():
    """Функция, создающая клиента, который бронирует ресурс"""

    return get_user_model().objects.create_user(username="client", password="password")


def book(resource, user, start, hours=1, status=BookingStatus.CONFIRMED):
    """Функция, создающая бронь ресурса на указанное число часов с заданным статусом"""

    return Booking.objects.create(
        resource=resource,
        user=user,
        start_at=start,
        end_at=start + timedelta(hours=hours),
        guests=1,
        status=status,
    )


@pytest.mark.django_db
def test_overlapping_bookings_are_rejected(resource, user):
    """Функция, проверяющая, что база данных отклоняет пересекающиеся брони одного ресурса"""

    start = timezone.now()
    book(resource, user, start, hours=2)

    with pytest.raises(IntegrityError):
        book(resource, user, start + timedelta(hours=1))


@pytest.mark.django_db
def test_adjacent_bookings_are_allowed(resource, user):
    """Функция, проверяющая, что брони встык не считаются пересекающимися"""

    start = timezone.now()
    book(resource, user, start)
    book(resource, user, start + timedelta(hours=1))

    assert Booking.objects.count() == 2


@pytest.mark.django_db
def test_cancelled_booking_does_not_block_slot(resource, user):
    """Функция, проверяющая, что отменённая бронь не занимает период ресурса"""

    start = timezone.now()
    book(resource, user, start, status=BookingStatus.CANCELLED)
    book(resource, user, start)

    assert Booking.objects.count() == 2

from datetime import time, timedelta

import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.bookings.models import AvailabilityRule, BlockedInterval, Resource, ResourceKind, Weekday

pytestmark = pytest.mark.django_db


@pytest.fixture
def resource() -> Resource:
    """Создаёт ресурс для проверки расписания и блокировок."""

    return Resource.objects.create(name="Room 101", kind=ResourceKind.UNIVERSITY_ROOM, capacity=4)


def test_resource_supports_multiple_rules_and_blocks(resource: Resource) -> None:
    """Ресурс хранит разные часы в разные дни и несколько интервалов в день."""

    for weekday, start, end in [(0, 9, 12), (0, 13, 18), (2, 10, 16)]:
        AvailabilityRule.objects.create(
            resource=resource, weekday=weekday, start_time=time(start), end_time=time(end)
        )

    start_at = timezone.now() + timedelta(days=1)
    BlockedInterval.objects.create(
        resource=resource, start_at=start_at, end_at=start_at + timedelta(hours=1), reason="Repair"
    )
    BlockedInterval.objects.create(
        resource=resource,
        start_at=start_at + timedelta(days=1),
        end_at=start_at + timedelta(days=2),
    )

    assert list(resource.availability_rules.values_list("weekday", "start_time", "end_time")) == [
        (Weekday.MONDAY, time(9), time(12)),
        (Weekday.MONDAY, time(13), time(18)),
        (Weekday.WEDNESDAY, time(10), time(16)),
    ]
    assert resource.blocked_intervals.count() == 2


@pytest.mark.parametrize(
    ("weekday", "start_time", "end_time"),
    [
        (-1, time(9), time(10)),
        (7, time(9), time(10)),
        (0, time(10), time(10)),
        (0, time(12), time(9)),
    ],
)
def test_invalid_availability_rule_is_rejected_by_database(
    resource: Resource, weekday: int, start_time: time, end_time: time
) -> None:
    """База данных запрещает неверный день недели и неположительный интервал."""

    with pytest.raises(IntegrityError), transaction.atomic():
        AvailabilityRule.objects.create(
            resource=resource, weekday=weekday, start_time=start_time, end_time=end_time
        )


def test_duplicate_availability_rule_is_rejected(resource: Resource) -> None:
    """База данных запрещает одинаковые правила для одного ресурса."""

    fields = {
        "resource": resource,
        "weekday": Weekday.MONDAY,
        "start_time": time(9),
        "end_time": time(18),
    }
    AvailabilityRule.objects.create(**fields)

    with pytest.raises(IntegrityError), transaction.atomic():
        AvailabilityRule.objects.create(**fields)


@pytest.mark.parametrize("duration", [timedelta(0), timedelta(hours=-1)])
def test_invalid_blocked_interval_is_rejected(
    resource: Resource, duration: timedelta
) -> None:
    """База данных запрещает блокировки с неположительной длительностью."""

    start_at = timezone.now()

    with pytest.raises(IntegrityError), transaction.atomic():
        BlockedInterval.objects.create(
            resource=resource, start_at=start_at, end_at=start_at + duration
        )


def test_availability_is_deleted_with_resource(resource: Resource) -> None:
    """При удалении ресурса его расписание и блокировки также удаляются."""

    AvailabilityRule.objects.create(
        resource=resource, weekday=Weekday.MONDAY, start_time=time(9), end_time=time(18)
    )
    start_at = timezone.now()
    BlockedInterval.objects.create(
        resource=resource, start_at=start_at, end_at=start_at + timedelta(hours=1)
    )

    resource.delete()

    assert not AvailabilityRule.objects.exists()
    assert not BlockedInterval.objects.exists()

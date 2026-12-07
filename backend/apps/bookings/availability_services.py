from datetime import datetime, time

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError

from apps.accounts.models import Role, User
from apps.bookings.models import AvailabilityRule, BlockedInterval, Resource, Weekday


def _owned_resource(*, actor: User, resource_id: int, lock: bool = False) -> Resource:
    """Проверяет роль и владельца ресурса; при записи блокирует строку ресурса."""

    if not actor.is_active or actor.role != Role.MANAGER:
        raise PermissionDenied()

    resources = Resource.objects.all()
    if lock:
        resources = resources.select_for_update()

    try:
        resource = resources.get(pk=resource_id)
    except Resource.DoesNotExist as exc:
        raise NotFound() from exc

    if resource.manager_id != actor.pk:
        raise PermissionDenied()

    return resource


@transaction.atomic
def availability_schedule_get(*, actor: User, resource_id: int) -> list[AvailabilityRule]:
    """Возвращает согласованный снимок еженедельного расписания владельцу."""

    resource = _owned_resource(actor=actor, resource_id=resource_id, lock=True)
    return list(resource.availability_rules.all())


@transaction.atomic
def availability_schedule_replace(
    *, actor: User, resource_id: int, rules: list[dict]
) -> list[AvailabilityRule]:
    """Атомарно заменяет расписание после проверки всех интервалов.

    Интервалы одного дня не пересекаются; соседние интервалы разрешены.
    Пустой список удаляет все правила расписания.
    """

    resource = _owned_resource(actor=actor, resource_id=resource_id, lock=True)
    ordered_rules = sorted(rules, key=lambda rule: (rule["weekday"], rule["start_time"]))
    previous_ends: dict[int, time] = {}
    new_rules = []

    for rule in ordered_rules:
        weekday = rule["weekday"]
        start_time = rule["start_time"]
        end_time = rule["end_time"]

        if weekday not in Weekday.values or start_time >= end_time:
            raise ValidationError({"rules": ["Invalid weekday or time interval."]})

        previous_end = previous_ends.get(weekday)
        if previous_end is not None and start_time < previous_end:
            raise ValidationError({"rules": ["Schedule intervals must not overlap."]})

        previous_ends[weekday] = end_time
        new_rules.append(AvailabilityRule(resource=resource, **rule))

    resource.availability_rules.all().delete()
    return AvailabilityRule.objects.bulk_create(new_rules)


@transaction.atomic
def availability_block_create(
    *, actor: User, resource_id: int, start_at: datetime, end_at: datetime, reason: str = ""
) -> BlockedInterval:
    """Создаёт будущую блокировку без отмены ранее оформленных броней."""

    resource = _owned_resource(actor=actor, resource_id=resource_id, lock=True)

    if timezone.is_naive(start_at) or timezone.is_naive(end_at):
        raise ValidationError({"start_at": ["Dates must include a timezone."]})

    if start_at >= end_at:
        raise ValidationError({"end_at": ["End time must be after start time."]})

    if start_at < timezone.now():
        raise ValidationError({"start_at": ["Start time must not be in the past."]})

    block = BlockedInterval(
        resource=resource, start_at=start_at, end_at=end_at, reason=reason
    )
    block.full_clean()
    block.save()
    return block


@transaction.atomic
def availability_block_delete(*, actor: User, resource_id: int, block_id: int) -> None:
    """Удаляет блокировку только у указанного ресурса его владельцем."""

    resource = _owned_resource(actor=actor, resource_id=resource_id, lock=True)

    try:
        block = resource.blocked_intervals.get(pk=block_id)
    except BlockedInterval.DoesNotExist as exc:
        raise NotFound() from exc

    block.delete()

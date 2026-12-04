from datetime import timedelta

import pytest
from django.db import IntegrityError, transaction
from django.utils import timezone

from apps.accounts.models import Role, User
from apps.bookings.models import ModerationStatus, ResourceModerationLog

pytestmark = pytest.mark.django_db


@pytest.fixture
def moderator() -> User:
    """Функция, создающая пользователя с ролью администратора"""

    return User.objects.create_user(username="moderator", role=Role.ADMIN)


def _log_fields(moderator: User, **changes: object) -> dict:
    """Функция, возвращающая допустимые поля записи журнала с заменёнными значениями"""

    fields = {
        "resource_id": 1,
        "actor": moderator,
        "previous_status": ModerationStatus.PENDING,
        "moderation_status": ModerationStatus.APPROVED,
    }
    return fields | changes


@pytest.mark.parametrize(
    "changes",
    [
        {"previous_status": "UNKNOWN"},
        {"moderation_status": "UNKNOWN"},
        {"moderation_status": ModerationStatus.PENDING},
    ],
    ids=["unknown-previous", "unknown-new", "pending-new"],
)
def test_log_constraints_reject_invalid_statuses(moderator, changes):
    """Функция, проверяющая ограничения базы данных на статусы журнала"""

    with pytest.raises(IntegrityError), transaction.atomic():
        ResourceModerationLog.objects.create(**_log_fields(moderator, **changes))

    assert not ResourceModerationLog.objects.exists()


def test_log_accepts_every_decision_status(moderator):
    """Функция, проверяющая допустимость трёх статусов решения в журнале"""

    for status in (ModerationStatus.APPROVED, ModerationStatus.REJECTED, ModerationStatus.HIDDEN):
        ResourceModerationLog.objects.create(**_log_fields(moderator, moderation_status=status))

    assert ResourceModerationLog.objects.count() == 3


def test_log_is_ordered_by_creation_time_and_pk(moderator):
    """Функция, проверяющая порядок записей журнала без явной сортировки"""

    now = timezone.now()
    second = ResourceModerationLog.objects.create(
        **_log_fields(moderator, moderation_status=ModerationStatus.HIDDEN, created_at=now)
    )
    first = ResourceModerationLog.objects.create(
        **_log_fields(moderator, created_at=now - timedelta(minutes=1))
    )
    third = ResourceModerationLog.objects.create(
        **_log_fields(moderator, moderation_status=ModerationStatus.REJECTED, created_at=now)
    )

    assert list(ResourceModerationLog.objects.all()) == [first, second, third]


def test_log_str_shows_status_transition(moderator):
    """Функция, проверяющая текстовое представление записи журнала"""

    event = ResourceModerationLog(**_log_fields(moderator, resource_id=7))

    assert str(event) == "7: PENDING -> APPROVED"

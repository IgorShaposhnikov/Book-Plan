import pytest
from django.utils import timezone
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError

from apps.accounts.models import Role, User
from apps.bookings.exceptions import ModerationStatusUnchanged
from apps.bookings.models import (
    REJECTION_REASON_MAX_LENGTH,
    ModerationStatus,
    Resource,
    ResourceModerationLog,
)
from apps.bookings.services import resource_approve, resource_hide, resource_reject

pytestmark = pytest.mark.django_db


@pytest.fixture
def moderator() -> User:
    """Функция, создающая пользователя с ролью администратора"""

    return User.objects.create_user(username="moderator", role=Role.ADMIN)


def test_resource_approve_saves_decision_and_audit(moderator, listing_factory):
    """Функция, проверяющая сохранение решения и записи журнала при одобрении"""

    listing = listing_factory()
    before = timezone.now()

    result = resource_approve(actor=moderator, resource_id=listing.pk)

    listing.refresh_from_db()
    assert result.pk == listing.pk
    assert listing.moderation_status == ModerationStatus.APPROVED
    assert listing.moderated_by == moderator
    assert before <= listing.moderated_at <= listing.updated_at
    event = ResourceModerationLog.objects.get()
    assert event.resource_id == listing.pk
    assert event.actor == moderator
    assert event.previous_status == ModerationStatus.PENDING
    assert event.moderation_status == ModerationStatus.APPROVED
    assert event.created_at == listing.moderated_at


def test_resource_reject_strips_reason(moderator, listing_factory):
    """Функция, проверяющая удаление пробелов по краям причины отклонения"""

    listing = listing_factory()

    resource_reject(actor=moderator, resource_id=listing.pk, rejection_reason="  Reason \n")

    listing.refresh_from_db()
    assert listing.moderation_status == ModerationStatus.REJECTED
    assert listing.rejection_reason == "Reason"
    assert ResourceModerationLog.objects.get().rejection_reason == "Reason"


@pytest.mark.parametrize(
    "reason", ["", " \t\n", "x" * (REJECTION_REASON_MAX_LENGTH + 1)], ids=["empty", "blank", "long"]
)
def test_resource_reject_validates_reason(moderator, listing_factory, reason):
    """Функция, проверяющая пустую и слишком длинную причину отклонения"""

    listing = listing_factory()

    with pytest.raises(ValidationError) as error:
        resource_reject(actor=moderator, resource_id=listing.pk, rejection_reason=reason)

    assert "rejection_reason" in error.value.detail
    listing.refresh_from_db()
    assert listing.moderation_status == ModerationStatus.PENDING
    assert not ResourceModerationLog.objects.exists()


def test_resource_hide_after_reject_clears_reason(moderator, listing_factory):
    """Функция, проверяющая сброс текущей причины и сохранение истории решений"""

    listing = listing_factory()
    resource_reject(actor=moderator, resource_id=listing.pk, rejection_reason="Reason")

    resource_hide(actor=moderator, resource_id=listing.pk)

    listing.refresh_from_db()
    assert listing.moderation_status == ModerationStatus.HIDDEN
    assert listing.rejection_reason == ""
    rejected, hidden = ResourceModerationLog.objects.filter(resource_id=listing.pk)
    assert rejected.rejection_reason == "Reason"
    assert hidden.previous_status == ModerationStatus.REJECTED


@pytest.mark.parametrize(
    "decide",
    [
        lambda actor, pk: resource_approve(actor=actor, resource_id=pk),
        lambda actor, pk: resource_reject(actor=actor, resource_id=pk, rejection_reason="Reason"),
        lambda actor, pk: resource_hide(actor=actor, resource_id=pk),
    ],
    ids=["approve", "reject", "hide"],
)
def test_repeated_decision_is_rejected_without_changes(moderator, listing_factory, decide):
    """Функция, проверяющая отказ при повторном решении с тем же статусом"""

    listing = listing_factory()
    decide(moderator, listing.pk)
    listing.refresh_from_db()
    decided_at = listing.moderated_at

    with pytest.raises(ModerationStatusUnchanged):
        decide(moderator, listing.pk)

    listing.refresh_from_db()
    assert listing.moderated_at == decided_at
    assert ResourceModerationLog.objects.count() == 1


@pytest.mark.parametrize(
    "user_fields",
    [{"role": Role.CLIENT}, {"role": Role.MANAGER}, {"role": Role.ADMIN, "is_active": False}],
    ids=["client", "manager", "inactive-admin"],
)
def test_resource_moderation_requires_active_admin(listing_factory, user_fields):
    """Функция, проверяющая запрет модерации для пользователей без права администратора"""

    actor = User.objects.create_user(username="denied", **user_fields)
    listing = listing_factory()

    with pytest.raises(PermissionDenied):
        resource_approve(actor=actor, resource_id=listing.pk)

    listing.refresh_from_db()
    assert listing.moderation_status == ModerationStatus.PENDING
    assert not ResourceModerationLog.objects.exists()


def test_resource_moderation_of_unknown_listing_raises_not_found(moderator):
    """Функция, проверяющая ошибку для несуществующего объявления"""

    with pytest.raises(NotFound):
        resource_approve(actor=moderator, resource_id=999999)


def test_resource_moderation_ignores_unrelated_invalid_fields(moderator, listing_factory):
    """Функция, проверяющая, что устаревшие значения других полей не блокируют модерацию"""

    client_user = User.objects.create_user(username="client", role=Role.CLIENT)
    listing = listing_factory(manager=client_user)
    Resource.objects.filter(pk=listing.pk).update(name="")

    resource_approve(actor=moderator, resource_id=listing.pk)

    listing.refresh_from_db()
    assert listing.moderation_status == ModerationStatus.APPROVED

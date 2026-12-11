from datetime import datetime, timedelta, timezone as datetime_timezone

import pytest
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.bookings.models import AvailabilityRule, BlockedInterval, Resource, ResourceKind

pytestmark = pytest.mark.django_db


@pytest.fixture
def manager() -> User:
    """Создаёт владельца ресурса."""

    return User.objects.create_user(username="manager", role=Role.MANAGER)


@pytest.fixture
def resource(manager: User) -> Resource:
    """Создаёт ресурс с назначенным владельцем."""

    return Resource.objects.create(
        name="Room 101", kind=ResourceKind.UNIVERSITY_ROOM, capacity=4, manager=manager
    )


@pytest.fixture
def manager_client(manager: User) -> APIClient:
    """Возвращает API-клиент владельца."""

    client = APIClient()
    client.force_authenticate(user=manager)
    return client


def _schedule_url(resource: Resource) -> str:
    """Возвращает адрес расписания."""

    return reverse("manager-resource-schedule", args=[resource.pk])


def _blocks_url(resource: Resource) -> str:
    """Возвращает адрес создания блокировки."""

    return reverse("manager-resource-block-create", args=[resource.pk])


def _block_payload() -> dict:
    """Формирует корректный будущий интервал блокировки."""

    start = timezone.now() + timedelta(days=1)
    return {
        "start_at": start.isoformat(),
        "end_at": (start + timedelta(hours=1)).isoformat(),
        "reason": "Repair",
    }


def _rule(weekday: int, start: str, end: str) -> dict:
    """Формирует правило расписания."""

    return {"weekday": weekday, "start_time": start, "end_time": end}


def test_schedule_can_be_replaced_and_read(manager_client: APIClient, resource: Resource):
    """Владелец читает расписание, заменяет его и очищает пустым списком."""

    url = _schedule_url(resource)
    assert manager_client.get(url).data == {"rules": []}

    rules = [_rule(2, "10:00", "16:00"), _rule(0, "09:00", "12:00")]
    assert manager_client.put(url, {"rules": rules}, format="json").status_code == 200
    response = manager_client.get(url)
    assert response.status_code == 200
    assert [rule["weekday"] for rule in response.data["rules"]] == [0, 2]

    replacement = [_rule(1, "08:00", "17:00")]
    assert manager_client.put(url, {"rules": replacement}, format="json").status_code == 200
    assert list(resource.availability_rules.values_list("weekday", flat=True)) == [1]

    assert manager_client.put(url, {"rules": []}, format="json").status_code == 200
    assert not resource.availability_rules.exists()


@pytest.mark.parametrize(
    "rules",
    [
        [_rule(7, "09:00", "10:00")],
        [_rule(0, "12:00", "09:00")],
        [_rule(0, "09:00", "09:00")],
        [_rule(0, "09:00", "12:00"), _rule(0, "11:00", "13:00")],
        [_rule(0, "09:00", "12:00"), _rule(0, "09:00", "12:00")],
    ],
)
def test_invalid_schedule_preserves_previous_rules(
    manager_client: APIClient, resource: Resource, rules: list[dict]
):
    """Ошибочное расписание не удаляет прежние правила."""

    url = _schedule_url(resource)
    assert (
        manager_client.put(url, {"rules": [_rule(1, "08:00", "17:00")]}, format="json").status_code
        == 200
    )

    response = manager_client.put(url, {"rules": rules}, format="json")

    assert response.status_code == 400
    assert list(resource.availability_rules.values_list("weekday", flat=True)) == [1]


def test_adjacent_schedule_rules_are_allowed(manager_client: APIClient, resource: Resource):
    """Соседние интервалы не считаются пересекающимися."""

    rules = [_rule(0, "09:00", "12:00"), _rule(0, "12:00", "18:00")]
    response = manager_client.put(_schedule_url(resource), {"rules": rules}, format="json")

    assert response.status_code == 200
    assert resource.availability_rules.count() == 2


def test_owner_can_create_and_delete_block(manager_client: APIClient, resource: Resource):
    """Владелец создаёт блокировку и удаляет её по идентификатору."""

    response = manager_client.post(_blocks_url(resource), _block_payload(), format="json")

    assert response.status_code == 201, response.data
    block = resource.blocked_intervals.get()
    assert response.data["id"] == block.pk
    assert block.reason == "Repair"

    url = reverse("manager-resource-block-delete", args=[resource.pk, block.pk])
    assert manager_client.delete(url).status_code == 204
    assert not resource.blocked_intervals.exists()
    assert manager_client.delete(url).status_code == 404


@pytest.mark.parametrize("field", ["start_at", "end_at"])
def test_block_requires_explicit_timezone(
    manager_client: APIClient, resource: Resource, field: str
):
    """Даты без смещения отклоняются до преобразования в часовой пояс проекта."""

    payload = _block_payload()
    local_date = timezone.localtime(datetime.fromisoformat(payload[field]))
    payload[field] = local_date.replace(tzinfo=None).isoformat()

    response = manager_client.post(_blocks_url(resource), payload, format="json")

    assert response.status_code == 400
    assert response.data["code"] == "VALIDATION_ERROR"
    assert field in response.data["details"]
    assert not resource.blocked_intervals.exists()


@pytest.mark.parametrize("offset", ["Z", "+03:00"])
def test_block_accepts_explicit_timezone(
    manager_client: APIClient, resource: Resource, offset: str
):
    """UTC и явное смещение сохраняют один и тот же абсолютный период."""

    start = timezone.now().replace(microsecond=0) + timedelta(days=1)
    end = start + timedelta(hours=1)
    tz = datetime_timezone.utc if offset == "Z" else datetime_timezone(timedelta(hours=3))
    payload = {
        "start_at": start.astimezone(tz).isoformat().replace("+00:00", "Z"),
        "end_at": end.astimezone(tz).isoformat().replace("+00:00", "Z"),
    }

    response = manager_client.post(_blocks_url(resource), payload, format="json")

    assert response.status_code == 201, response.data
    block = resource.blocked_intervals.get()
    assert (block.start_at, block.end_at) == (start, end)


@pytest.mark.parametrize("past", [True, False])
def test_invalid_block_interval(manager_client: APIClient, resource: Resource, past: bool):
    """Прошедшие блокировки и интервалы с неверным порядком дат запрещены."""

    start = timezone.now() + timedelta(days=-1 if past else 1)
    end = start + timedelta(hours=1 if past else -1)
    payload = {"start_at": start.isoformat(), "end_at": end.isoformat()}

    response = manager_client.post(_blocks_url(resource), payload, format="json")

    assert response.status_code == 400
    assert not resource.blocked_intervals.exists()


@pytest.mark.parametrize("role", [Role.MANAGER, Role.CLIENT, Role.ADMIN])
def test_non_owner_cannot_manage_availability(resource: Resource, role: str):
    """Чужой менеджер и другие роли не могут читать или менять доступность."""

    user = User.objects.create_user(username="other", role=role)
    client = APIClient()
    client.force_authenticate(user=user)
    start = timezone.now() + timedelta(days=1)
    block = BlockedInterval.objects.create(
        resource=resource, start_at=start, end_at=start + timedelta(hours=1)
    )
    delete_url = reverse("manager-resource-block-delete", args=[resource.pk, block.pk])

    assert client.get(_schedule_url(resource)).status_code == 403
    assert client.put(_schedule_url(resource), {"rules": []}, format="json").status_code == 403
    assert client.post(_blocks_url(resource), _block_payload(), format="json").status_code == 403
    assert client.delete(delete_url).status_code == 403
    assert BlockedInterval.objects.filter(pk=block.pk).exists()


def test_block_cannot_be_deleted_through_another_resource(
    manager_client: APIClient, resource: Resource, manager: User
):
    """Идентификатор блокировки проверяется вместе с идентификатором ресурса."""

    other = Resource.objects.create(
        name="Room 102", kind=resource.kind, capacity=4, manager=manager
    )
    start = timezone.now() + timedelta(days=1)
    block = BlockedInterval.objects.create(
        resource=other, start_at=start, end_at=start + timedelta(hours=1)
    )
    url = reverse("manager-resource-block-delete", args=[resource.pk, block.pk])

    assert manager_client.delete(url).status_code == 404
    assert BlockedInterval.objects.filter(pk=block.pk).exists()


def test_schedule_replace_rolls_back_on_write_error(
    manager_client: APIClient, resource: Resource, monkeypatch: pytest.MonkeyPatch
):
    """Сбой записи новых правил откатывает удаление старого расписания."""

    from django.db import IntegrityError

    url = _schedule_url(resource)
    assert (
        manager_client.put(url, {"rules": [_rule(0, "09:00", "18:00")]}, format="json").status_code
        == 200
    )

    def fail(*args, **kwargs):
        raise IntegrityError("Simulated write failure")

    monkeypatch.setattr(AvailabilityRule.objects, "bulk_create", fail)
    response = manager_client.put(url, {"rules": [_rule(1, "09:00", "18:00")]}, format="json")

    assert response.status_code == 500
    assert list(resource.availability_rules.values_list("weekday", flat=True)) == [0]

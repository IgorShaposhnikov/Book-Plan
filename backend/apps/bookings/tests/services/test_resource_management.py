from collections.abc import Callable
from unittest.mock import Mock, patch

import pytest
from rest_framework.exceptions import PermissionDenied
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.bookings.models import Resource, ResourceActivationLog
from apps.bookings.resource_services import resource_create, resource_delete, resource_update

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize("operation", [resource_update, resource_delete])
@pytest.mark.parametrize(
    "identity", ["foreign_manager", "client", "inactive_manager", "inactive_admin"]
)
def test_resource_service_denies_unauthorized_actor(
    operation: Callable[..., Resource | None],
    identity: str,
    resource: Resource,
    resource_manager: User,
) -> None:
    """Функция, проверяющая защиту записи при прямом вызове сервиса без API"""

    if identity == "foreign_manager":
        actor = User.objects.create_user(username="foreign", role=Role.MANAGER)
    elif identity == "client":
        actor = User.objects.create_user(username="client_actor", role=Role.CLIENT)
    else:
        actor = resource_manager
        actor.is_active = False
        if identity == "inactive_admin":
            actor.role = Role.ADMIN
        actor.save()
    original = Resource.objects.filter(pk=resource.pk).values().get()

    with pytest.raises(PermissionDenied):
        operation(actor=actor, resource_id=resource.pk)

    assert Resource.objects.filter(pk=resource.pk).values().get() == original


@pytest.mark.parametrize("method", ["patch", "delete"])
def test_write_rechecks_owner_after_api_permission_check(
    method: str, resource: Resource, resource_manager: User
) -> None:
    """Функция, проверяющая повторную проверку владельца после смены назначения ресурса"""

    other_manager = User.objects.create_user(username="replacement", role=Role.MANAGER)
    client = APIClient()
    client.force_authenticate(user=resource_manager)

    def get_stale_resource(*, resource_id: int) -> Resource:
        """Функция, меняющая владельца в базе после чтения объекта для проверки прав API"""

        Resource.objects.filter(pk=resource_id).update(manager=other_manager)
        return resource

    with patch("apps.bookings.manager_apis.resource_get", side_effect=get_stale_resource):
        response = getattr(client, method)(
            f"/api/v1/provider/listings/{resource.pk}/", {"is_active": False}, format="json"
        )

    assert response.status_code == 403
    assert response.json()["code"] == "ACCESS_DENIED"
    resource.refresh_from_db()
    assert resource.manager_id == other_manager.pk
    assert resource.is_active is True


def test_resource_update_does_not_transfer_ownership(
    resource: Resource, resource_manager: User, admin_user: User
) -> None:
    """Функция, проверяющая сохранность владельца и модерации при прямом вызове сервиса"""

    updated = resource_update(
        actor=resource_manager,
        resource_id=resource.pk,
        manager_id=admin_user.pk,
        moderation_status="HIDDEN",
        name="Новое название",
    )

    assert updated.name == "Новое название"
    assert updated.manager_id == resource_manager.pk
    assert updated.moderation_status == resource.moderation_status


def test_resource_create_denies_client(client_user: User) -> None:
    """Функция, проверяющая запрет создания ресурса клиентом при прямом вызове сервиса"""

    with pytest.raises(PermissionDenied):
        resource_create(actor=client_user, name="Ресурс", kind="HOTEL_ROOM", capacity=2)

    assert not Resource.objects.exists()


@pytest.mark.parametrize("as_admin", [False, True])
@pytest.mark.parametrize("is_active", [False, True])
def test_resource_update_rolls_back_on_activation_log_failure(
    as_admin: bool,
    is_active: bool,
    resource: Resource,
    resource_manager: User,
    admin_user: User,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Функция, проверяющая откат всех изменений ресурса при ошибке сохранения аудита"""

    Resource.objects.filter(pk=resource.pk).update(is_active=not is_active)
    original = Resource.objects.filter(pk=resource.pk).values().get()
    actor = admin_user if as_admin else resource_manager
    monkeypatch.setattr(
        ResourceActivationLog, "save", Mock(side_effect=RuntimeError("Simulated log failure"))
    )

    with pytest.raises(RuntimeError, match="Simulated log failure"):
        resource_update(
            actor=actor, resource_id=resource.pk, name="Новое название", is_active=is_active
        )

    assert Resource.objects.filter(pk=resource.pk).values().get() == original
    assert not ResourceActivationLog.objects.exists()

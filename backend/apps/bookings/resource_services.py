from django.db import transaction
from django.db.models.deletion import ProtectedError
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError

from apps.accounts.models import Role, User
from apps.bookings.exceptions import ResourceInUse
from apps.bookings.models import Resource
from apps.bookings.permissions import resource_can_manage
from apps.bookings.services import _resource_activation_log_create


def _managed_resource_get(*, actor: User, resource_id: int) -> Resource:
    """Функция, блокирующая ресурс и проверяющая право автора изменять его в транзакции"""

    try:
        resource = Resource.objects.select_for_update().get(pk=resource_id)
    except Resource.DoesNotExist as exc:
        raise NotFound() from exc
    if not resource_can_manage(user=actor, resource=resource):
        raise PermissionDenied()
    return resource


def resource_create(*, actor: User, manager_id: int | None = None, **fields: object) -> Resource:
    """Функция, создающая ресурс менеджера без возможности присвоить чужого владельца"""

    if (
        not actor.is_authenticated
        or not actor.is_active
        or actor.role not in (Role.MANAGER, Role.ADMIN)
    ):
        raise PermissionDenied()
    if actor.role == Role.MANAGER:
        if manager_id is not None and manager_id != actor.pk:
            raise PermissionDenied()
        manager_id = actor.pk
    if manager_id is None:
        raise ValidationError({"manager": ["Select a resource manager."]})
    resource = Resource(
        manager_id=manager_id,
        **{
            key: fields[key]
            for key in ("name", "kind", "capacity", "is_active", "status")
            if key in fields
        },
    )
    resource.full_clean()
    resource.save()
    return resource


@transaction.atomic
def resource_update(*, actor: User, resource_id: int, **fields: object) -> Resource:
    """Функция, изменяющая разрешённые свойства ресурса с проверкой прав и аудитом активности

    Владелец не меняется: администратор может исправить ресурс и после смены роли владельца
    """

    resource = _managed_resource_get(actor=actor, resource_id=resource_id)
    was_active = resource.is_active
    for field in ("name", "kind", "capacity", "is_active", "status"):
        if field in fields:
            setattr(resource, field, fields[field])
    resource.full_clean(exclude=["manager"])
    resource.save()
    if resource.is_active != was_active:
        _resource_activation_log_create(actor=actor, resource=resource)
    return resource


@transaction.atomic
def resource_delete(*, actor: User, resource_id: int) -> None:
    """Функция, удаляющая свой ресурс без броней и сохраняющая историю существующих броней"""

    resource = _managed_resource_get(actor=actor, resource_id=resource_id)
    try:
        resource.delete()
    except ProtectedError as exc:
        raise ResourceInUse() from exc

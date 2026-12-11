import pytest
from django.contrib.auth.models import AnonymousUser
from rest_framework.request import Request
from rest_framework.test import APIRequestFactory

from apps.accounts.models import Role, User
from apps.bookings.models import Booking, Resource
from apps.bookings.permissions import IsResourceManager


@pytest.mark.parametrize(
    ("role", "is_active", "manager_id", "expected"),
    [
        (Role.MANAGER, True, 1, True),
        (Role.MANAGER, True, 2, False),
        (Role.MANAGER, True, None, False),
        (Role.MANAGER, False, 1, False),
        (Role.CLIENT, True, 1, False),
        (Role.ADMIN, True, 2, True),
        (Role.ADMIN, True, None, True),
        (Role.ADMIN, False, 2, False),
    ],
)
@pytest.mark.parametrize("is_booking", [False, True])
def test_object_permission_checks_role_state_and_owner(
    role: str, is_active: bool, manager_id: int | None, expected: bool, is_booking: bool
) -> None:
    """Функция, проверяющая объектные права ресурса и связанной брони без обращения к базе"""

    request = Request(APIRequestFactory().get("/"))
    request.user = User(pk=1, role=role, is_active=is_active)
    resource = Resource(manager_id=manager_id)
    obj = Booking(resource=resource) if is_booking else resource

    assert IsResourceManager().has_object_permission(request, object(), obj) is expected


def test_permission_denies_anonymous_user() -> None:
    """Функция, проверяющая запрет доступа гостю даже для ресурса без владельца"""

    request = Request(APIRequestFactory().get("/"))
    request.user = AnonymousUser()
    permission = IsResourceManager()

    assert permission.has_permission(request, object()) is False
    assert permission.has_object_permission(request, object(), Resource(manager_id=None)) is False

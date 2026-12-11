import pytest
from django.test import Client
from django.urls import reverse
from django.utils import timezone

from apps.accounts.models import Role, User
from apps.bookings.models import ModerationStatus, Resource, ResourceActivationLog, ResourceKind

pytestmark = pytest.mark.django_db


@pytest.fixture
def admin_client() -> Client:
    """Функция, возвращающая клиент админки, вошедший от имени администратора"""

    user = User.objects.create_user(
        username="admin", role=Role.ADMIN, is_staff=True, is_superuser=True
    )
    client = Client()
    client.force_login(user)
    return client


@pytest.fixture
def resource(resource_manager: User) -> Resource:
    """Функция, создающая активный одобренный ресурс"""

    return Resource.objects.create(
        name="Room 101",
        kind=ResourceKind.UNIVERSITY_ROOM,
        capacity=4,
        manager=resource_manager,
        moderation_status=ModerationStatus.APPROVED,
    )


def test_change_form_shows_is_active_as_readonly(admin_client: Client, resource: Resource):
    """Функция, проверяющая, что в форме ресурса нет поля для изменения активности"""

    url = reverse("admin:bookings_resource_change", args=[resource.pk])
    response = admin_client.get(url)

    assert response.status_code == 200
    assert "is_active" not in response.context["adminform"].form.fields
    assert b'name="is_active"' not in response.content


def _resource_form_data(*, resource: Resource) -> dict[str, object]:
    """Функция, подготавливающая данные формы изменения ресурса"""

    created_at = timezone.localtime(resource.created_at)
    return {
        "created_at_0": created_at.strftime("%Y-%m-%d"),
        "created_at_1": created_at.strftime("%H:%M:%S"),
        "kind": resource.kind,
        "name": "Room 102",
        "capacity": 4,
        "status": resource.status,
        "manager": resource.manager_id,
        "moderation_status": resource.moderation_status,
        "rejection_reason": "",
        "moderated_at_0": "",
        "moderated_at_1": "",
        "moderated_by": "",
        "is_active": "",
    }


def test_change_form_post_does_not_change_is_active(admin_client: Client, resource: Resource):
    """Функция, проверяющая, что сохранение формы не меняет активность и не пишет журнал"""

    url = reverse("admin:bookings_resource_change", args=[resource.pk])
    data = _resource_form_data(resource=resource)
    response = admin_client.post(url, data)

    assert response.status_code == 302
    resource.refresh_from_db()
    assert resource.name == "Room 102"
    assert resource.is_active is True
    assert not ResourceActivationLog.objects.exists()


@pytest.mark.parametrize("role", [None, Role.CLIENT, Role.ADMIN])
def test_change_form_requires_owner_with_manager_role(
    admin_client: Client, resource: Resource, role: str | None
) -> None:
    """Функция, проверяющая запрет сохранения формы без менеджера или с владельцем другой роли"""

    data = _resource_form_data(resource=resource)
    data["manager"] = (
        User.objects.create_user(username="invalid-owner", role=role).pk if role else ""
    )
    original = Resource.objects.values().get(pk=resource.pk)

    response = admin_client.post(
        reverse("admin:bookings_resource_change", args=[resource.pk]), data
    )

    assert response.status_code == 200
    assert "manager" in response.context["adminform"].form.errors
    assert Resource.objects.values().get(pk=resource.pk) == original

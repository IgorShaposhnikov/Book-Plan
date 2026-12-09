from collections.abc import Callable
from datetime import datetime, timedelta

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.accounts.services import user_role_change
from apps.bookings.models import (
    Booking,
    BookingStatus,
    Resource,
    ResourceActivationAction,
    ResourceActivationLog,
    ResourceKind,
)

pytestmark = pytest.mark.django_db
LISTINGS_URL = "/api/v1/provider/listings/"
BOOKINGS_URL = "/api/v1/provider/bookings/"


@pytest.fixture
def manager_client(resource_manager: User) -> APIClient:
    """Функция, создающая клиент API с правами менеджера ресурсов"""

    client = APIClient()
    client.force_authenticate(user=resource_manager)
    return client


@pytest.fixture
def incoming_booking(
    resource: Resource, client_user: User, times: tuple[datetime, datetime]
) -> Booking:
    """Функция, создающая входящую бронь ресурса тестового менеджера"""

    return Booking.objects.create(
        resource=resource, user=client_user, start_at=times[0], end_at=times[1], guests=2
    )


@pytest.mark.parametrize("kind", ResourceKind.values)
@pytest.mark.parametrize("method", ["get", "put", "patch", "delete"])
@pytest.mark.parametrize("as_admin", [False, True])
def test_owner_and_admin_can_manage_resource(
    kind: str,
    method: str,
    as_admin: bool,
    admin_client: APIClient,
    manager_client: APIClient,
    listing_factory: Callable[..., Resource],
) -> None:
    """Функция, проверяющая операции владельца и администратора для ресурсов каждого домена"""

    resource = listing_factory(kind=kind)
    client = admin_client if as_admin else manager_client
    payload = {"title": "Новое название", "category": kind, "capacity": 8, "is_active": False}

    response = getattr(client, method)(f"{LISTINGS_URL}{resource.pk}/", payload, format="json")

    if method == "delete":
        assert response.status_code == 204
        assert not Resource.objects.filter(pk=resource.pk).exists()
        return
    assert response.status_code == 200
    assert response.json()["id"] == resource.pk
    resource.refresh_from_db()
    if method in ("put", "patch"):
        assert resource.name == payload["title"]
        assert resource.capacity == 8
        assert resource.is_active is False
    else:
        assert resource.is_active is True


@pytest.mark.parametrize("kind", ResourceKind.values)
@pytest.mark.parametrize("method", ["get", "put", "patch", "delete"])
def test_manager_cannot_access_foreign_resource(
    kind: str,
    method: str,
    resource_manager: User,
    manager_client: APIClient,
    listing_factory: Callable[..., Resource],
) -> None:
    """Функция, проверяющая ошибку доступа и сохранность чужого ресурса при любом методе"""

    other_manager = User.objects.create_user(username="other_manager", role=Role.MANAGER)
    resource = listing_factory(kind=kind, manager=other_manager)
    original = Resource.objects.filter(pk=resource.pk).values().get()

    response = getattr(manager_client, method)(
        f"{LISTINGS_URL}{resource.pk}/?provider={resource_manager.pk}",
        {"title": "Чужое изменение", "is_active": False, "capacity": 0},
        format="json",
    )

    assert response.status_code == 403
    assert response.json() == {
        "code": "ACCESS_DENIED",
        "message": "You do not have permission to perform this action.",
        "details": {},
    }
    assert Resource.objects.filter(pk=resource.pk).values().get() == original


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("get", LISTINGS_URL),
        ("post", LISTINGS_URL),
        ("get", f"{LISTINGS_URL}1/"),
        ("put", f"{LISTINGS_URL}1/"),
        ("patch", f"{LISTINGS_URL}1/"),
        ("delete", f"{LISTINGS_URL}1/"),
        ("get", BOOKINGS_URL),
        ("get", f"{BOOKINGS_URL}1/"),
    ],
)
@pytest.mark.parametrize("identity", ["anonymous", "client", "inactive_manager", "inactive_admin"])
def test_manager_endpoints_deny_other_users(method: str, path: str, identity: str) -> None:
    """Функция, проверяющая запрет всех менеджерских методов для гостя, клиента и заблокированных"""

    client = APIClient()
    if identity != "anonymous":
        role = (
            Role.CLIENT
            if identity == "client"
            else (Role.ADMIN if identity == "inactive_admin" else Role.MANAGER)
        )
        user = User.objects.create_user(
            username=identity, role=role, is_active=not identity.startswith("inactive")
        )
        client.force_authenticate(user=user)

    response = getattr(client, method)(path, {}, format="json")

    assert response.status_code == 403
    assert response.json()["code"] == (
        "UNAUTHORIZED" if identity == "anonymous" else "ACCESS_DENIED"
    )


def test_manager_creates_resource_with_server_assigned_owner(
    manager_client: APIClient, resource_manager: User
) -> None:
    """Функция, проверяющая создание своего ресурса с обязательной модерацией"""

    response = manager_client.post(
        LISTINGS_URL,
        {"title": "Аудитория 42", "category": ResourceKind.UNIVERSITY_ROOM, "capacity": 20},
        format="json",
    )

    assert response.status_code == 201
    resource = Resource.objects.get(pk=response.json()["id"])
    assert resource.manager_id == resource_manager.pk
    assert resource.moderation_status == "PENDING"


def test_manager_cannot_create_resource_for_another_manager(
    manager_client: APIClient, admin_user: User
) -> None:
    """Функция, проверяющая запрет подмены владельца при создании ресурса"""

    response = manager_client.post(
        LISTINGS_URL,
        {
            "title": "Подмена",
            "category": ResourceKind.HOTEL_ROOM,
            "capacity": 2,
            "manager": admin_user.pk,
        },
        format="json",
    )

    assert response.status_code == 403
    assert not Resource.objects.exists()


def test_admin_creates_resource_for_selected_manager(
    admin_client: APIClient, resource_manager: User
) -> None:
    """Функция, проверяющая создание ресурса администратором с выбранным менеджером"""

    response = admin_client.post(
        LISTINGS_URL,
        {
            "title": "Номер 5",
            "category": ResourceKind.HOTEL_ROOM,
            "capacity": 2,
            "manager": resource_manager.pk,
        },
        format="json",
    )

    assert response.status_code == 201
    assert Resource.objects.get(pk=response.json()["id"]).manager_id == resource_manager.pk


@pytest.mark.parametrize(
    "field", ["manager", "manager_id", "moderation_status", "moderated_by", "provider"]
)
def test_manager_cannot_change_protected_fields(
    field: str, manager_client: APIClient, resource: Resource, admin_user: User
) -> None:
    """Функция, проверяющая запрет смены владельца и обхода модерации через тело запроса"""

    original = Resource.objects.filter(pk=resource.pk).values().get()

    response = manager_client.patch(
        f"{LISTINGS_URL}{resource.pk}/", {field: admin_user.pk}, format="json"
    )

    assert response.status_code == 400
    assert response.json()["code"] == "VALIDATION_ERROR"
    assert field in response.json()["details"]
    assert Resource.objects.filter(pk=resource.pk).values().get() == original


@pytest.mark.parametrize("payload", [{"capacity": 0}, {"category": "INVALID"}, {"title": ""}])
def test_manager_update_validates_resource(
    payload: dict, manager_client: APIClient, resource: Resource
) -> None:
    """Функция, проверяющая серверную валидацию свойств своего ресурса"""

    response = manager_client.patch(f"{LISTINGS_URL}{resource.pk}/", payload, format="json")

    assert response.status_code == 400
    assert response.json()["code"] == "VALIDATION_ERROR"
    resource.refresh_from_db()
    assert resource.capacity == 4


def test_put_requires_main_resource_fields(manager_client: APIClient, resource: Resource) -> None:
    """Функция, проверяющая обязательные свойства при полной замене ресурса"""

    response = manager_client.put(f"{LISTINGS_URL}{resource.pk}/", {"capacity": 8}, format="json")

    assert response.status_code == 400
    assert set(response.json()["details"]) == {"title", "category"}


@pytest.mark.parametrize("method", ["get", "put", "patch", "delete"])
def test_missing_resource_returns_not_found(method: str, manager_client: APIClient) -> None:
    """Функция, проверяющая отличие отсутствующего ресурса от чужого"""

    response = getattr(manager_client, method)(f"{LISTINGS_URL}999999/", {}, format="json")

    assert response.status_code == 404
    assert response.json()["code"] == "NOT_FOUND"


@pytest.mark.parametrize("path", [LISTINGS_URL, BOOKINGS_URL])
@pytest.mark.parametrize("value", ["abc", "0", "9223372036854775808"])
def test_manager_detail_validates_id(path: str, value: str, manager_client: APIClient) -> None:
    """Функция, проверяющая контролируемую ошибку для неверного идентификатора объекта"""

    response = manager_client.get(f"{path}{value}/")

    assert response.status_code == 400
    assert response.json()["code"] == "VALIDATION_ERROR"


@pytest.mark.parametrize("status", BookingStatus.values)
def test_resource_with_booking_cannot_be_deleted(
    status: str, manager_client: APIClient, incoming_booking: Booking
) -> None:
    """Функция, проверяющая сохранение ресурса и истории броней при попытке удаления"""

    Booking.objects.filter(pk=incoming_booking.pk).update(status=status)

    response = manager_client.delete(f"{LISTINGS_URL}{incoming_booking.resource_id}/")

    assert response.status_code == 409
    assert response.json()["code"] == "RESOURCE_IN_USE"
    assert Resource.objects.filter(pk=incoming_booking.resource_id).exists()
    assert Booking.objects.filter(pk=incoming_booking.pk).exists()


def test_manager_reads_incoming_booking(
    manager_client: APIClient, incoming_booking: Booking
) -> None:
    """Функция, проверяющая чтение брони ресурса текущего менеджера"""

    response = manager_client.get(f"{BOOKINGS_URL}{incoming_booking.pk}/")

    assert response.status_code == 200
    assert response.json()["resource"]["id"] == incoming_booking.resource_id
    assert response.json()["client"]["id"] == incoming_booking.user_id


def test_manager_cannot_read_foreign_booking(incoming_booking: Booking) -> None:
    """Функция, проверяющая ошибку доступа к брони чужого ресурса по её идентификатору"""

    manager = User.objects.create_user(username="outsider", role=Role.MANAGER)
    client = APIClient()
    client.force_authenticate(user=manager)

    response = client.get(f"{BOOKINGS_URL}{incoming_booking.pk}/")

    assert response.status_code == 403
    assert response.json()["code"] == "ACCESS_DENIED"


def test_admin_reads_foreign_booking(admin_client: APIClient, incoming_booking: Booking) -> None:
    """Функция, проверяющая обход ограничения владельца для администратора"""

    response = admin_client.get(f"{BOOKINGS_URL}{incoming_booking.pk}/")

    assert response.status_code == 200
    assert response.json()["id"] == incoming_booking.pk


def test_manager_booking_list_cannot_override_owner(
    manager_client: APIClient,
    incoming_booking: Booking,
    listing_factory: Callable[..., Resource],
) -> None:
    """Функция, проверяющая изоляцию броней до пагинации при подмене фильтра владельца"""

    other_manager = User.objects.create_user(username="outsider", role=Role.MANAGER)
    foreign_resource = listing_factory(manager=other_manager)
    Booking.objects.create(
        resource=foreign_resource,
        user=incoming_booking.user,
        start_at=incoming_booking.start_at,
        end_at=incoming_booking.end_at,
        guests=1,
    )

    response = manager_client.get(BOOKINGS_URL, {"provider": other_manager.pk, "page_size": 1})

    assert response.status_code == 200
    assert response.json()["count"] == 1
    assert [row["id"] for row in response.json()["results"]] == [incoming_booking.pk]


def test_admin_lists_all_resources_and_bookings(
    admin_client: APIClient,
    incoming_booking: Booking,
    listing_factory: Callable[..., Resource],
) -> None:
    """Функция, проверяющая доступ администратора ко всем ресурсам и входящим броням"""

    unassigned = listing_factory(manager=None)

    resources = admin_client.get(LISTINGS_URL)
    bookings = admin_client.get(BOOKINGS_URL)
    unassigned_detail = admin_client.get(f"{LISTINGS_URL}{unassigned.pk}/")

    assert resources.status_code == bookings.status_code == unassigned_detail.status_code == 200
    assert {row["id"] for row in resources.json()["results"]} == {
        incoming_booking.resource_id,
        unassigned.pk,
    }
    assert [row["id"] for row in bookings.json()["results"]] == [incoming_booking.pk]


def test_admin_can_update_unassigned_resource(
    admin_client: APIClient, listing_factory: Callable[..., Resource]
) -> None:
    """Функция, проверяющая изменение старого ресурса без назначенного менеджера"""

    resource = listing_factory(manager=None)

    response = admin_client.patch(
        f"{LISTINGS_URL}{resource.pk}/", {"is_active": False}, format="json"
    )

    assert response.status_code == 200
    resource.refresh_from_db()
    assert resource.is_active is False
    assert resource.manager_id is None


@pytest.mark.parametrize("manager_identity", ["missing", "client", "unknown"])
def test_admin_create_requires_valid_manager(
    manager_identity: str, admin_client: APIClient, client_user: User
) -> None:
    """Функция, проверяющая обязательное назначение существующего менеджера при создании"""

    payload = {"title": "Номер 5", "category": ResourceKind.HOTEL_ROOM, "capacity": 2}
    if manager_identity != "missing":
        payload["manager"] = client_user.pk if manager_identity == "client" else 999999

    response = admin_client.post(LISTINGS_URL, payload, format="json")

    assert response.status_code == 400
    assert response.json()["code"] == "VALIDATION_ERROR"
    assert "manager" in response.json()["details"]
    assert not Resource.objects.exists()


def test_missing_incoming_booking_returns_not_found(manager_client: APIClient) -> None:
    """Функция, проверяющая ответ для отсутствующей входящей брони"""

    response = manager_client.get(f"{BOOKINGS_URL}999999/")

    assert response.status_code == 404
    assert response.json()["code"] == "NOT_FOUND"


def test_manager_deactivation_blocks_new_bookings_and_preserves_existing(
    manager_client: APIClient, incoming_booking: Booking
) -> None:
    """Функция, проверяющая влияние изменения активности через API на каталог и бронирования"""

    client = APIClient()
    client.force_authenticate(user=incoming_booking.user)
    resource_id = incoming_booking.resource_id

    deactivated = manager_client.patch(
        f"{LISTINGS_URL}{resource_id}/", {"is_active": False}, format="json"
    )
    catalogue = client.get("/api/v1/listings/")
    new_booking = client.post(
        "/api/v1/bookings/",
        {
            "resource": resource_id,
            "start_at": incoming_booking.end_at.isoformat(),
            "end_at": (
                incoming_booking.end_at + (incoming_booking.end_at - incoming_booking.start_at)
            ).isoformat(),
            "guests": 1,
        },
        format="json",
    )

    assert deactivated.status_code == 200
    assert catalogue.status_code == 200
    assert catalogue.json()["count"] == 0
    assert new_booking.status_code == 400
    assert new_booking.json()["code"] == "RESOURCE_UNAVAILABLE"
    incoming_booking.refresh_from_db()
    assert incoming_booking.status == BookingStatus.CONFIRMED
    assert Booking.objects.count() == 1


@pytest.mark.parametrize("method", ["put", "patch"])
@pytest.mark.parametrize("as_admin", [False, True])
@pytest.mark.parametrize("is_active", [False, True])
def test_resource_update_records_activation_audit_once(
    method: str,
    as_admin: bool,
    is_active: bool,
    manager_client: APIClient,
    admin_client: APIClient,
    resource: Resource,
    resource_manager: User,
    admin_user: User,
) -> None:
    """Функция, проверяющая аудит смены активности и отсутствие дублей при повторе запроса"""

    Resource.objects.filter(pk=resource.pk).update(is_active=not is_active)
    client = admin_client if as_admin else manager_client
    actor = admin_user if as_admin else resource_manager
    payload = {
        "title": resource.name,
        "category": resource.kind,
        "capacity": resource.capacity,
        "is_active": is_active,
    }
    url = f"{LISTINGS_URL}{resource.pk}/"

    response = getattr(client, method)(url, payload, format="json")

    assert response.status_code == 200
    resource.refresh_from_db()
    assert resource.is_active is is_active
    log = ResourceActivationLog.objects.get()
    assert log.resource_id == resource.pk
    assert log.actor_id == actor.pk
    assert log.action == (
        ResourceActivationAction.ACTIVATED if is_active else ResourceActivationAction.DEACTIVATED
    )

    repeated = getattr(client, method)(url, payload, format="json")

    assert repeated.status_code == 200
    assert ResourceActivationLog.objects.count() == 1


@pytest.mark.parametrize("method", ["put", "patch"])
def test_metadata_update_does_not_record_activation_audit(
    method: str, manager_client: APIClient, resource: Resource
) -> None:
    """Функция, проверяющая отсутствие события активности при изменении только свойств ресурса"""

    response = getattr(manager_client, method)(
        f"{LISTINGS_URL}{resource.pk}/",
        {"title": "Новое название", "category": resource.kind, "capacity": 8},
        format="json",
    )

    assert response.status_code == 200
    assert not ResourceActivationLog.objects.exists()


@pytest.mark.parametrize("method", ["put", "patch"])
@pytest.mark.parametrize("role", [Role.CLIENT, Role.ADMIN])
def test_admin_updates_resource_of_former_manager(
    method: str,
    role: str,
    admin_client: APIClient,
    admin_user: User,
    resource_manager: User,
    incoming_booking: Booking,
) -> None:
    """Функция, проверяющая правку ресурса бывшего менеджера с сохранением броней и скрытия"""

    resource = incoming_booking.resource
    original_booking = Booking.objects.filter(pk=incoming_booking.pk).values().get()
    user_role_change(actor=admin_user, user_id=resource_manager.pk, role=role)

    response = getattr(admin_client, method)(
        f"{LISTINGS_URL}{resource.pk}/",
        {"title": "Новое название", "category": resource.kind, "capacity": 8, "is_active": True},
        format="json",
    )

    assert response.status_code == 200
    resource.refresh_from_db()
    assert resource.name == "Новое название"
    assert resource.manager_id == resource_manager.pk
    assert resource.manager.role == role
    assert resource.is_active is True
    assert not ResourceActivationLog.objects.exists()
    client = APIClient()
    client.force_authenticate(user=incoming_booking.user)
    catalog = client.get("/api/v1/listings/")
    assert catalog.status_code == 200
    assert catalog.json()["count"] == 0
    unavailable = client.post(
        "/api/v1/bookings/",
        {
            "resource": resource.pk,
            "start_at": incoming_booking.end_at.isoformat(),
            "end_at": (incoming_booking.end_at + timedelta(hours=1)).isoformat(),
            "guests": 1,
        },
        format="json",
    )
    assert unavailable.status_code == 400
    assert unavailable.json()["code"] == "RESOURCE_UNAVAILABLE"
    assert Booking.objects.filter(pk=incoming_booking.pk).values().get() == original_booking
    assert Booking.objects.count() == 1

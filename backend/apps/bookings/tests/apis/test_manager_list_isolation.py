from collections.abc import Callable
from datetime import datetime

import pytest
from django.utils import timezone
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.bookings.models import Booking, BookingStatus, ModerationStatus, Resource, ResourceKind

pytestmark = pytest.mark.django_db
LISTINGS_URL = "/api/v1/provider/listings/"
BOOKINGS_URL = "/api/v1/provider/bookings/"


@pytest.fixture
def manager_data(
    resource_manager: User,
    client_user: User,
    listing_factory: Callable[..., Resource],
    times: tuple[datetime, datetime],
) -> dict:
    """Функция, создающая перемежающиеся ресурсы и брони двух менеджеров во всех доменах"""

    other_manager = User.objects.create_user(username="other_manager", role=Role.MANAGER)
    data = {"other_manager": other_manager, "listings": {}, "bookings": {}}
    for kind in ResourceKind.values:
        data["listings"][kind] = []
        data["bookings"][kind] = []
        for index, status in enumerate(BookingStatus.values):
            for manager in (resource_manager, other_manager, None):
                resource = listing_factory(
                    kind=kind,
                    manager=manager,
                    name=f"Meeting {kind} {index}",
                    is_active=index != 1,
                    moderation_status=(
                        ModerationStatus.HIDDEN if index == 2 else ModerationStatus.PENDING
                    ),
                )
                booking = Booking.objects.create(
                    resource=resource,
                    user=client_user,
                    start_at=times[0],
                    end_at=times[1],
                    guests=1,
                    status=status,
                )
                if manager == resource_manager:
                    data["listings"][kind].append(resource.pk)
                    data["bookings"][kind].append(booking.pk)
    return data


@pytest.mark.parametrize("kind", ResourceKind.values)
@pytest.mark.parametrize(
    ("url", "entity"), [(LISTINGS_URL, "listings"), (BOOKINGS_URL, "bookings")]
)
def test_manager_search_and_pagination_stay_within_own_data(
    kind: str, url: str, entity: str, resource_manager: User, manager_data: dict
) -> None:
    """Функция, проверяющая поиск, количество и все страницы только среди своих записей"""

    client = APIClient()
    client.force_authenticate(user=resource_manager)
    params = {
        "category": kind,
        "search": "mEeTiNg",
        "provider": manager_data["other_manager"].pk,
        "manager": manager_data["other_manager"].pk,
        "page_size": 1,
    }
    expected_ids = list(reversed(manager_data[entity][kind]))
    actual_ids = []
    for page in range(1, len(expected_ids) + 2):
        response = client.get(url, params | {"page": page})

        assert response.status_code == 200
        body = response.json()
        assert body["count"] == len(expected_ids)
        assert body["page"] == page
        assert body["page_size"] == 1
        assert len(body["results"]) == (1 if page <= len(expected_ids) else 0)
        actual_ids.extend(row["id"] for row in body["results"])
    assert actual_ids == expected_ids


@pytest.mark.parametrize("url", [LISTINGS_URL, BOOKINGS_URL])
def test_manager_without_resources_sees_empty_list(url: str, manager_data: dict) -> None:
    """Функция, проверяющая пустой список при наличии только чужих и неназначенных ресурсов"""

    manager = User.objects.create_user(username="empty_manager", role=Role.MANAGER)
    client = APIClient()
    client.force_authenticate(user=manager)

    response = client.get(url, {"provider": manager_data["other_manager"].pk})

    assert response.status_code == 200
    assert response.json() == {"count": 0, "page": 1, "page_size": 20, "results": []}


@pytest.mark.parametrize("url", [LISTINGS_URL, BOOKINGS_URL])
def test_search_matching_only_foreign_resource_returns_empty(
    url: str, resource_manager: User, manager_data: dict
) -> None:
    """Функция, проверяющая отсутствие чужих записей и их количества в результатах поиска"""

    foreign = Resource.objects.filter(manager=manager_data["other_manager"]).first()
    foreign.name = "Private foreign resource"
    foreign.save(update_fields=["name"])
    Booking.objects.filter(resource=foreign).update(user=resource_manager)
    client = APIClient()
    client.force_authenticate(user=resource_manager)

    response = client.get(url, {"search": "private", "provider": foreign.manager_id})

    assert response.status_code == 200
    assert response.json()["count"] == 0
    assert response.json()["results"] == []


@pytest.mark.parametrize("url", [LISTINGS_URL, BOOKINGS_URL])
def test_reassigned_resource_disappears_from_previous_managers_lists(
    url: str, resource_manager: User, manager_data: dict
) -> None:
    """Функция, проверяющая применение текущего владельца ресурса при каждом запросе списка"""

    client = APIClient()
    client.force_authenticate(user=resource_manager)
    assert client.get(url).json()["count"] == 9
    Resource.objects.filter(manager=resource_manager).update(manager=manager_data["other_manager"])

    response = client.get(url)

    assert response.status_code == 200
    assert response.json()["count"] == 0
    assert response.json()["results"] == []
    client.force_authenticate(user=manager_data["other_manager"])
    assert client.get(url).json()["count"] == 18


@pytest.mark.parametrize("status", BookingStatus.values)
def test_booking_filters_cannot_escape_manager_scope(
    status: str, resource_manager: User, client_user: User, manager_data: dict
) -> None:
    """Функция, проверяющая совместную фильтрацию броней по клиенту, датам и статусу"""

    client = APIClient()
    client.force_authenticate(user=resource_manager)
    expected = Booking.objects.filter(resource__manager=resource_manager, status=status)
    day = timezone.localdate(expected.first().start_at).isoformat()

    response = client.get(
        BOOKINGS_URL,
        {
            "status": status,
            "client": client_user.pk,
            "date_from": day,
            "date_to": day,
            "provider": manager_data["other_manager"].pk,
            "ordering": "start_at",
        },
    )

    assert response.status_code == 200
    assert response.json()["count"] == 3
    assert [row["id"] for row in response.json()["results"]] == list(
        expected.order_by("start_at", "id").values_list("pk", flat=True)
    )


@pytest.mark.parametrize("field", ["username", "email", "first_name", "last_name"])
def test_booking_search_by_client_is_limited_to_own_resources(
    field: str, resource_manager: User, client_user: User, manager_data: dict
) -> None:
    """Функция, проверяющая поиск клиента без раскрытия его броней у другого менеджера"""

    User.objects.filter(pk=client_user.pk).update(**{field: "UniqueSearchMarker"})
    client = APIClient()
    client.force_authenticate(user=resource_manager)

    response = client.get(BOOKINGS_URL, {"search": "uniquesearchmarker"})

    assert response.status_code == 200
    assert response.json()["count"] == 9
    assert {row["id"] for row in response.json()["results"]} == {
        pk for ids in manager_data["bookings"].values() for pk in ids
    }


@pytest.mark.parametrize("url", [LISTINGS_URL, BOOKINGS_URL])
def test_admin_sees_all_owners_and_unassigned_resources(
    url: str, admin_client: APIClient, manager_data: dict
) -> None:
    """Функция, проверяющая доступ администратора ко всем записям при поиске и пагинации"""

    response = admin_client.get(url, {"search": "meeting", "page_size": 100})

    assert response.status_code == 200
    assert response.json()["count"] == 27
    assert len(response.json()["results"]) == 27


def test_admin_booking_provider_filter_is_preserved(
    admin_client: APIClient, manager_data: dict
) -> None:
    """Функция, проверяющая фильтр владельца входящих броней для администратора"""

    other_manager = manager_data["other_manager"]
    response = admin_client.get(BOOKINGS_URL, {"provider": other_manager.pk, "search": "meeting"})

    assert response.status_code == 200
    assert response.json()["count"] == 9
    assert {row["id"] for row in response.json()["results"]} == set(
        Booking.objects.filter(resource__manager=other_manager).values_list("pk", flat=True)
    )


def test_booking_search_rejects_overlong_query(resource_manager: User) -> None:
    """Функция, проверяющая ограничение длины поискового запроса входящих броней"""

    client = APIClient()
    client.force_authenticate(user=resource_manager)

    response = client.get(BOOKINGS_URL, {"search": "a" * 256})

    assert response.status_code == 400
    assert response.json()["code"] == "VALIDATION_ERROR"
    assert set(response.json()["details"]) == {"search"}

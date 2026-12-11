from collections.abc import Callable
from datetime import datetime

import pytest
from rest_framework.test import APIClient

from apps.accounts.models import User
from apps.bookings.models import Booking, ModerationStatus, Resource, ResourceKind

pytestmark = pytest.mark.django_db


@pytest.mark.parametrize("kind", ResourceKind.values)
def test_unassigned_resource_becomes_bookable_only_after_manager_assignment(
    kind: str,
    listing_factory: Callable[..., Resource],
    resource_manager: User,
    user: User,
    admin_client: APIClient,
    times: tuple[datetime, datetime],
) -> None:
    """Функция, проверяющая доступность старого ресурса до назначения менеджера и после"""

    resource = listing_factory(kind=kind, manager=None, moderation_status=ModerationStatus.APPROVED)
    client = APIClient()
    client.force_authenticate(user=user)
    start, end = times
    payload = {
        "resource": resource.pk,
        "start_at": start.isoformat(),
        "end_at": end.isoformat(),
        "guests": 1,
    }

    catalog = client.get("/api/v1/listings/", {"page_size": 1})
    assert catalog.status_code == 200
    assert catalog.json() == {"count": 0, "page": 1, "page_size": 1, "results": []}
    admin_list = admin_client.get("/api/v1/admin/listings/")
    assert admin_list.status_code == 200
    assert admin_list.json()["results"][0]["id"] == resource.pk
    assert admin_list.json()["results"][0]["provider"] is None
    unavailable = client.post("/api/v1/bookings/", payload, format="json")
    assert unavailable.status_code == 400
    assert unavailable.json()["code"] == "RESOURCE_UNAVAILABLE"
    assert not Booking.objects.exists()

    resource.manager = resource_manager
    resource.full_clean()
    resource.save(update_fields=["manager", "updated_at"])

    catalog = client.get("/api/v1/listings/")
    assert catalog.status_code == 200
    assert catalog.json()["count"] == 1
    assert [row["id"] for row in catalog.json()["results"]] == [resource.pk]
    created = client.post("/api/v1/bookings/", payload, format="json")
    assert created.status_code == 201
    assert Booking.objects.get(pk=created.json()["id"]).resource_id == resource.pk

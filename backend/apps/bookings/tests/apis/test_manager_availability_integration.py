from io import StringIO

import pytest
from django.core.management import call_command
from django.urls import reverse
from rest_framework.test import APIClient

from apps.accounts.models import Role, User
from apps.bookings.models import Resource, ResourceKind

pytestmark = pytest.mark.django_db


def test_merged_migration_plan():
    """Проверяет отсутствие конфликтов в объединённом графе миграций."""

    call_command("migrate", plan=True, stdout=StringIO())


def test_manager_and_availability_routes_work_together():
    """Проверяет список ресурсов и настройку расписания одним менеджером."""

    manager = User.objects.create_user(username="integration_manager", role=Role.MANAGER)
    resource = Resource.objects.create(
        manager=manager, name="Room", kind=ResourceKind.UNIVERSITY_ROOM, capacity=4
    )
    client = APIClient()
    client.force_authenticate(user=manager)

    assert client.get(reverse("provider-listing-list")).status_code == 200
    url = reverse("manager-resource-schedule", args=[resource.pk])
    rules = [{"weekday": 0, "start_time": "09:00:00", "end_time": "18:00:00"}]
    assert client.put(url, {"rules": rules}, format="json").status_code == 200
    assert client.get(url).data == {"rules": rules}

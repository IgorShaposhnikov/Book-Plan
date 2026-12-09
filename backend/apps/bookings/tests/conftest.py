from collections.abc import Callable
from datetime import datetime, timedelta

import pytest
from django.contrib.auth import get_user_model
from django.utils import timezone

from apps.accounts.models import Role, User
from apps.bookings.models import ModerationStatus, Resource, ResourceKind


@pytest.fixture
def resource_manager() -> User:
    """Функция, создающая менеджера для тестовых ресурсов"""

    return User.objects.create_user(username="resource_manager", role=Role.MANAGER)


@pytest.fixture
def listing_factory(resource_manager: User) -> Callable[..., Resource]:
    """Функция, предоставляющая создание объявлений для тестов"""

    def create_listing(**fields: object) -> Resource:
        """Функция, создающая объявление с указанными свойствами"""

        defaults = {
            "name": "Meeting room",
            "kind": ResourceKind.UNIVERSITY_ROOM,
            "capacity": 4,
            "manager": resource_manager,
        }
        return Resource.objects.create(**(defaults | fields))

    return create_listing


@pytest.fixture
def user() -> User:
    """Функция, создающая клиента, который бронирует ресурсы"""

    return get_user_model().objects.create_user(username="booking_alice", password="test-pass-123")


@pytest.fixture
def other_user() -> User:
    """Функция, создающая второго клиента для проверки изоляции броней"""

    return get_user_model().objects.create_user(username="booking_bob", password="test-pass-456")


@pytest.fixture
def resource(resource_manager: User) -> Resource:
    """Функция, создающая одобренный активный ресурс, доступный для бронирования"""

    return Resource.objects.create(
        kind=ResourceKind.UNIVERSITY_ROOM,
        name="Аудитория 101",
        capacity=4,
        manager=resource_manager,
        is_active=True,
        moderation_status=ModerationStatus.APPROVED,
    )


@pytest.fixture
def times() -> tuple[datetime, datetime]:
    """Функция, возвращающая начало и конец будущего часового периода"""

    start = (timezone.now() + timedelta(days=2)).replace(microsecond=0)
    return start, start + timedelta(hours=1)

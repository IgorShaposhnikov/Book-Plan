import pytest
from rest_framework.test import APIClient

from apps.accounts.models import Role, User


@pytest.fixture
def admin_user() -> User:
    """Функция, создающая администратора для проверки защищённого API"""

    return User.objects.create_user(
        username="admin", email="admin@example.com", password="test-pass", role=Role.ADMIN
    )


@pytest.fixture
def admin_client(admin_user: User) -> APIClient:
    """Функция, создающая API-клиент с правами администратора"""

    client = APIClient()
    client.force_authenticate(user=admin_user)
    return client


@pytest.fixture
def client_user() -> User:
    """Функция, создающая клиента, который оформляет брони"""

    return User.objects.create_user(
        username="client", email="client@example.com", first_name="Анна", last_name="Петрова"
    )

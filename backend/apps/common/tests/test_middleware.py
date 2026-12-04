import pytest
from rest_framework.test import APIClient

from apps.accounts.models import User


@pytest.mark.django_db
def test_api_validation_errors_are_in_english() -> None:
    """Функция, проверяющая, что встроенные сообщения валидации API приходят на английском"""

    client = APIClient()
    client.force_authenticate(user=User.objects.create_user(username="client"))

    response = client.get("/api/v1/listings/", {"page": "abc"})

    assert response.status_code == 400
    assert response.json()["details"]["page"] == ["A valid integer is required."]

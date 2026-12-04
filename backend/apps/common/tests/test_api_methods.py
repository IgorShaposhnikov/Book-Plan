import pytest
from rest_framework.authentication import SessionAuthentication
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.test import APIRequestFactory
from rest_framework.views import APIView

from apps.common.apis import api_methods


class ReadApi(APIView):
    """Класс, возвращающий результат операции чтения для проверки маршрутизации"""

    authentication_classes = []
    permission_classes = []

    def get(self, request: Request) -> Response:
        """Метод, возвращающий имя операции чтения"""

        return Response({"operation": "read"})


class CreateApi(APIView):
    """Класс, возвращающий переданные данные для проверки маршрутизации создания"""

    authentication_classes = []
    permission_classes = []

    def post(self, request: Request) -> Response:
        """Метод, возвращающий результат операции создания"""

        return Response({"operation": "create", "data": request.data}, status=201)


class AuthenticatedCreateApi(CreateApi):
    """Класс, ограничивающий операцию создания аутентифицированными пользователями"""

    authentication_classes = [SessionAuthentication]
    permission_classes = [IsAuthenticated]


@pytest.mark.parametrize("method", ["get", "head", "post", "options", "put"])
def test_api_methods_dispatches_and_preserves_http_behavior(method: str) -> None:
    """Функция, проверяющая маршрутизацию методов и общий заголовок разрешённых операций"""

    view = api_methods(methods={"GET": ReadApi, "POST": CreateApi})
    request = getattr(APIRequestFactory(), method)("/", {"value": "Example"}, format="json")

    response = view(request)

    assert set(response["Allow"].split(", ")) == {"GET", "HEAD", "POST", "OPTIONS"}
    assert response.status_code == {"post": 201, "put": 405}.get(method, 200)
    if method in ("get", "head"):
        assert response.data == {"operation": "read"}
    elif method == "post":
        assert response.data == {"operation": "create", "data": {"value": "Example"}}
    elif method == "put":
        assert response.data["code"] == "METHOD_NOT_ALLOWED"


def test_api_methods_preserves_operation_permissions() -> None:
    """Функция, проверяющая применение прав выбранной операции до выполнения её кода"""

    view = api_methods(methods={"GET": ReadApi, "POST": AuthenticatedCreateApi})
    factory = APIRequestFactory()

    assert view(factory.get("/")).status_code == 200
    denied = view(factory.post("/", {}, format="json"))

    assert denied.status_code == 403
    assert denied.data["code"] == "UNAUTHORIZED"


def test_api_methods_does_not_add_head_to_write_only_endpoint() -> None:
    """Функция, проверяющая отсутствие чтения у адреса только для создания"""

    view = api_methods(methods={"POST": CreateApi})

    response = view(APIRequestFactory().head("/"))

    assert response.status_code == 405
    assert set(response["Allow"].split(", ")) == {"POST", "OPTIONS"}

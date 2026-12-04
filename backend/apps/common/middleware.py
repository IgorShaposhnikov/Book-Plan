from collections.abc import Callable

from django.http import HttpRequest, HttpResponseBase
from django.utils import translation


class ApiEnglishMiddleware:
    """Класс, включающий английский язык для всех запросов к API, чтобы ошибки были на английском"""

    def __init__(self, get_response: Callable[[HttpRequest], HttpResponseBase]) -> None:
        """Метод, запоминающий следующий обработчик запроса"""

        self.get_response = get_response

    def __call__(self, request: HttpRequest) -> HttpResponseBase:
        """Метод, обрабатывающий запрос к API на английском, а остальные запросы без изменений"""

        if not request.path.startswith("/api/"):
            return self.get_response(request)
        with translation.override("en"):
            return self.get_response(request)

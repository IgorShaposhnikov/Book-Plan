from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response

from apps.bookings.models import Booking
from apps.bookings.selectors import booking_list
from apps.bookings.serializers import BookingCreateSerializer, BookingReadSerializer
from apps.bookings.services import booking_cancel, booking_create
from apps.common.pagination import MAX_DB_ID


class BookingViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    """Класс, предоставляющий клиенту список, карточку, создание и отмену его броней"""

    serializer_class = BookingReadSerializer

    @staticmethod
    def _parse_booking_id(value: str | None) -> int:
        """Метод, превращающий идентификатор из адреса в число или сообщающий об отсутствии брони"""

        try:
            booking_id = int(value)
        except (TypeError, ValueError) as exc:
            raise NotFound("Booking not found.") from exc
        if not 1 <= booking_id <= MAX_DB_ID:
            raise NotFound("Booking not found.")
        return booking_id

    def get_object(self) -> Booking:
        """Метод, проверяющий идентификатор в адресе перед поиском брони клиента"""

        self._parse_booking_id(self.kwargs.get(self.lookup_url_kwarg or self.lookup_field))
        return super().get_object()

    def get_queryset(self):
        """Метод, выбирающий брони текущего клиента от поздних к ранним"""

        return booking_list(client_id=self.request.user.pk, ordering="-start_at")

    def get_serializer_class(self):
        """Метод, выбирающий сериализатор по выполняемому действию"""

        if self.action == "create":
            return BookingCreateSerializer
        return BookingReadSerializer

    def create(self, request: Request) -> Response:
        """Метод, создающий бронь текущего клиента с проверенными свойствами"""

        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        booking = booking_create(user=request.user, **serializer.validated_data)
        return Response(
            BookingReadSerializer(booking).data,
            status=status.HTTP_201_CREATED,
        )

    @action(detail=True, methods=["post"], url_path="cancel")
    def cancel(self, request: Request, pk: str | None = None) -> Response:
        """Метод, отменяющий бронь текущего клиента и возвращающий её новое состояние"""

        booking = booking_cancel(user=request.user, booking_id=self._parse_booking_id(pk))
        return Response(BookingReadSerializer(booking).data)

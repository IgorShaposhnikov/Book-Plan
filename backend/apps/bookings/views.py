from typing import Any

from django.db.models import QuerySet
from django.utils.decorators import method_decorator
from django.utils.translation import override
from rest_framework import mixins, status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import NotFound
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response

from apps.accounts.permissions import IsAdminRole
from apps.bookings.catalog_apis import ListingListApi
from apps.bookings.selectors import resource_list
from apps.bookings.serializers import (
    AdminListingQuerySerializer,
    AdminListingReadSerializer,
    BookingCreateSerializer,
    BookingReadSerializer,
)
from apps.bookings.services import cancel_booking, create_booking, list_user_bookings


@method_decorator(override("en"), name="dispatch")
class BookingViewSet(mixins.ListModelMixin, mixins.RetrieveModelMixin, viewsets.GenericViewSet):
    serializer_class = BookingReadSerializer

    @staticmethod
    def _parse_booking_id(value):
        try:
            return int(value)
        except (TypeError, ValueError) as exc:
            raise NotFound("Booking not found.") from exc

    def get_object(self):
        self._parse_booking_id(self.kwargs.get(self.lookup_url_kwarg or self.lookup_field))
        return super().get_object()

    def get_queryset(self):
        return list_user_bookings(user=self.request.user)

    def get_serializer_class(self):
        if self.action == "create":
            return BookingCreateSerializer
        return BookingReadSerializer

    def create(self, request):
        serializer = self.get_serializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        booking = create_booking(user=request.user, **serializer.validated_data)
        return Response(
            BookingReadSerializer(booking).data,
            status=status.HTTP_201_CREATED,
        )

    @action(detail=True, methods=["post"], url_path="cancel")
    def cancel(self, request, pk=None):
        booking = cancel_booking(user=request.user, booking_id=self._parse_booking_id(pk))
        return Response(BookingReadSerializer(booking).data)


class AdminListingListApi(ListingListApi):
    """Класс, возвращающий администратору список объявлений"""

    permission_classes = [IsAuthenticated, IsAdminRole]
    InputSerializer = AdminListingQuerySerializer
    OutputSerializer = AdminListingReadSerializer

    def get_listings(self, request: Request, params: dict[str, Any]) -> tuple[int, QuerySet]:
        """Метод, возвращающий страницу объявлений с учётом административных фильтров"""

        return resource_list(**params)

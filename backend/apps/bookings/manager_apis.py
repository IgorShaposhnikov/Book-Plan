from rest_framework import serializers, status
from rest_framework.exceptions import NotFound
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.bookings.apis import (
    BookingDetailApi,
    BookingListApi,
    ObjectIdSerializer,
    ProviderListingListApi,
)
from apps.bookings.models import Resource, ResourceKind, ResourceStatus
from apps.bookings.permissions import IsResourceManager
from apps.bookings.resource_services import resource_create, resource_delete, resource_update
from apps.bookings.selectors import booking_get, provider_booking_list, resource_get
from apps.common.pagination import MAX_DB_ID, paginated_response_data


class ProviderResourceApi(APIView):
    """Класс, проверяющий доступ к конкретному ресурсу кабинета менеджера"""

    permission_classes = [IsResourceManager]

    class InputSerializer(ObjectIdSerializer):
        """Класс, проверяющий идентификатор ресурса из адреса"""

    class OutputSerializer(ProviderListingListApi.OutputSerializer):
        """Класс, представляющий ресурс кабинета менеджера"""

    def get_resource(self, request: Request, resource_id: str) -> Resource:
        """Метод, находящий ресурс и отклоняющий обращение к чужому объекту с ошибкой доступа"""

        serializer = ProviderResourceApi.InputSerializer(data={"id": resource_id})
        serializer.is_valid(raise_exception=True)
        resource = resource_get(resource_id=serializer.validated_data["id"])
        if resource is None:
            raise NotFound()
        self.check_object_permissions(request, resource)
        return resource


class ProviderListingDetailApi(ProviderResourceApi):
    """Класс, возвращающий менеджеру карточку своего ресурса"""

    def get(self, request: Request, resource_id: str) -> Response:
        """Метод, возвращающий ресурс после проверки прав на него"""

        resource = self.get_resource(request, resource_id)
        return Response(self.OutputSerializer(resource).data)


class ProviderListingCreateApi(APIView):
    """Класс, создающий ресурс с владельцем, назначенным на сервере"""

    permission_classes = [IsResourceManager]

    class InputSerializer(serializers.Serializer):
        """Класс, проверяющий редактируемые свойства ресурса без полей модерации"""

        title = serializers.CharField(source="name", max_length=255)
        category = serializers.ChoiceField(source="kind", choices=ResourceKind.choices)
        capacity = serializers.IntegerField(min_value=1, max_value=2147483647)
        is_active = serializers.BooleanField(required=False)
        status = serializers.ChoiceField(choices=ResourceStatus.choices, required=False)
        manager = serializers.IntegerField(
            source="manager_id", min_value=1, max_value=MAX_DB_ID, required=False
        )

        def validate(self, attrs: dict) -> dict:
            """Метод, отклоняющий неизвестные и защищённые поля запроса"""

            unknown_fields = set(self.initial_data) - set(self.fields)
            if unknown_fields:
                raise serializers.ValidationError(
                    {field: ["This field cannot be set."] for field in sorted(unknown_fields)}
                )
            return attrs

    class OutputSerializer(ProviderListingListApi.OutputSerializer):
        """Класс, представляющий созданный ресурс"""

    def post(self, request: Request) -> Response:
        """Метод, создающий ресурс текущего менеджера или выбранного администратором владельца"""

        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        resource = resource_create(actor=request.user, **serializer.validated_data)
        return Response(self.OutputSerializer(resource).data, status=status.HTTP_201_CREATED)


class ProviderListingUpdateApi(ProviderResourceApi):
    """Класс, изменяющий свойства и доступность ресурса его менеджером"""

    class InputSerializer(ProviderListingCreateApi.InputSerializer):
        """Класс, проверяющий изменения ресурса с запретом смены владельца"""

        def validate(self, attrs: dict) -> dict:
            """Метод, отклоняющий попытку переназначить ресурс через кабинет менеджера"""

            attrs = super().validate(attrs)
            if "manager_id" in attrs:
                raise serializers.ValidationError({"manager": ["This field cannot be changed."]})
            return attrs

    def _update(self, request: Request, resource_id: str, *, partial: bool) -> Response:
        """Метод, проверяющий объект до тела запроса и сохраняющий разрешённые изменения"""

        resource = self.get_resource(request, resource_id)
        serializer = self.InputSerializer(data=request.data, partial=partial)
        serializer.is_valid(raise_exception=True)
        resource = resource_update(
            actor=request.user, resource_id=resource.pk, **serializer.validated_data
        )
        return Response(self.OutputSerializer(resource).data)

    def put(self, request: Request, resource_id: str) -> Response:
        """Метод, заменяющий основные свойства своего ресурса"""

        return self._update(request, resource_id, partial=False)

    def patch(self, request: Request, resource_id: str) -> Response:
        """Метод, изменяющий отдельные свойства или активность своего ресурса"""

        return self._update(request, resource_id, partial=True)


class ProviderListingDeleteApi(ProviderResourceApi):
    """Класс, удаляющий свой ресурс при отсутствии связанных броней"""

    def delete(self, request: Request, resource_id: str) -> Response:
        """Метод, удаляющий ресурс после проверки владельца и сохранности истории"""

        resource = self.get_resource(request, resource_id)
        resource_delete(actor=request.user, resource_id=resource.pk)
        return Response(status=status.HTTP_204_NO_CONTENT)


class ProviderBookingListApi(APIView):
    """Класс, возвращающий входящие брони только по ресурсам текущего менеджера"""

    permission_classes = [IsResourceManager]

    class InputSerializer(BookingListApi.InputSerializer):
        """Класс, проверяющий фильтры входящих броней"""

        search = serializers.CharField(allow_blank=True, max_length=255, default="")

    class OutputSerializer(BookingListApi.OutputSerializer):
        """Класс, представляющий входящую бронь в списке менеджера"""

    def get(self, request: Request) -> Response:
        """Метод, возвращающий страницу броней с ограничением по владельцу на сервере"""

        serializer = self.InputSerializer(data=request.query_params.dict())
        serializer.is_valid(raise_exception=True)
        params = serializer.validated_data
        bookings = provider_booking_list(
            user=request.user,
            provider_id=params.get("provider"),
            client_id=params.get("client"),
            status=params.get("status"),
            date_from=params.get("date_from"),
            date_to=params.get("date_to"),
            category=params.get("category"),
            ordering=params["ordering"],
            search=params["search"],
        )
        return Response(
            paginated_response_data(
                queryset=bookings,
                serializer_class=self.OutputSerializer,
                page=params["page"],
                page_size=params["page_size"],
            )
        )


class ProviderBookingDetailApi(APIView):
    """Класс, возвращающий карточку входящей брони с проверкой владельца ресурса"""

    permission_classes = [IsResourceManager]

    class InputSerializer(ObjectIdSerializer):
        """Класс, проверяющий идентификатор входящей брони"""

    class OutputSerializer(BookingDetailApi.OutputSerializer):
        """Класс, представляющий карточку входящей брони менеджеру ресурса"""

    def get(self, request: Request, booking_id: str) -> Response:
        """Метод, возвращающий бронь после явной проверки объектных прав"""

        serializer = self.InputSerializer(data={"id": booking_id})
        serializer.is_valid(raise_exception=True)
        booking = booking_get(booking_id=serializer.validated_data["id"])
        if booking is None:
            raise NotFound()
        self.check_object_permissions(request, booking)
        return Response(self.OutputSerializer(booking).data)

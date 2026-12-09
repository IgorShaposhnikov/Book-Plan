from rest_framework import serializers, status
from rest_framework.exceptions import NotFound
from rest_framework.permissions import IsAuthenticated
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Role, User
from apps.accounts.permissions import IsAdminRole
from apps.accounts.selectors import user_get_display_name
from apps.bookings.models import (
    REJECTION_REASON_MAX_LENGTH,
    BookingStatus,
    Category,
    ModerationStatus,
    Reference,
    ReferenceType,
    Resource,
    ResourceKind,
    ResourceStatus,
)
from apps.bookings.permissions import IsResourceManager
from apps.bookings.selectors import (
    booking_get,
    booking_list,
    catalog_resource_list,
    category_get,
    category_list,
    reference_list,
    resource_get,
    resource_list,
)
from apps.bookings.services import (
    category_create,
    category_delete,
    category_update,
    reference_create,
    reference_delete,
    reference_update,
    resource_approve,
    resource_hide,
    resource_reject,
)
from apps.common.pagination import MAX_DB_ID, PaginationInputSerializer, paginated_response_data


class BookingPersonSerializer(serializers.Serializer):
    """Класс, представляющий клиента брони или менеджера ресурса"""

    id = serializers.IntegerField()
    email = serializers.EmailField()
    name = serializers.SerializerMethodField()

    def get_name(self, user: User) -> str:
        """Метод, возвращающий полное имя пользователя или его логин"""

        return user_get_display_name(user=user)


class BookingResourceSerializer(serializers.Serializer):
    """Класс, представляющий забронированный ресурс"""

    id = serializers.IntegerField()
    name = serializers.CharField()
    kind = serializers.CharField()


class BookingPeriodSerializer(serializers.Serializer):
    """Класс, представляющий начало и конец брони"""

    start_at = serializers.DateTimeField()
    end_at = serializers.DateTimeField()


class BookingListApi(APIView):
    """Класс, возвращающий администратору список всех броней платформы только для чтения"""

    permission_classes = [IsAdminRole]

    class InputSerializer(PaginationInputSerializer):
        """Класс, проверяющий параметры фильтрации, сортировки и пагинации броней"""

        status = serializers.ChoiceField(choices=BookingStatus.values, required=False)
        date_from = serializers.DateField(required=False)
        date_to = serializers.DateField(required=False)
        category = serializers.ChoiceField(choices=ResourceKind.values, required=False)
        provider = serializers.IntegerField(min_value=1, max_value=MAX_DB_ID, required=False)
        client = serializers.IntegerField(min_value=1, max_value=MAX_DB_ID, required=False)
        ordering = serializers.ChoiceField(
            choices=("-created_at", "created_at", "-start_at", "start_at"),
            default="-created_at",
        )

        def validate(self, attrs: dict) -> dict:
            """Метод, проверяющий, что начало отрезка дат не позже его конца"""

            date_from = attrs.get("date_from")
            date_to = attrs.get("date_to")
            if date_from is not None and date_to is not None and date_from > date_to:
                raise serializers.ValidationError(
                    {"date_to": ["date_to must not be earlier than date_from."]}
                )
            return attrs

    class OutputSerializer(serializers.Serializer):
        """Класс, представляющий основные данные брони в списке"""

        id = serializers.IntegerField()
        client = BookingPersonSerializer(source="user")
        resource = BookingResourceSerializer()
        period = BookingPeriodSerializer(source="*")
        status = serializers.CharField()
        created_at = serializers.DateTimeField()

    def get(self, request: Request) -> Response:
        """Метод, возвращающий страницу броней с общим количеством записей"""

        serializer = self.InputSerializer(data=request.query_params.dict())
        serializer.is_valid(raise_exception=True)
        params = serializer.validated_data

        bookings = booking_list(
            status=params.get("status"),
            date_from=params.get("date_from"),
            date_to=params.get("date_to"),
            category=params.get("category"),
            provider_id=params.get("provider"),
            client_id=params.get("client"),
            ordering=params["ordering"],
        )
        return Response(
            paginated_response_data(
                queryset=bookings,
                serializer_class=self.OutputSerializer,
                page=params["page"],
                page_size=params["page_size"],
            )
        )


class BookingDetailApi(APIView):
    """Класс, возвращающий администратору карточку брони по идентификатору"""

    permission_classes = [IsAdminRole]

    class InputSerializer(serializers.Serializer):
        """Класс, проверяющий идентификатор брони из адреса запроса"""

        id = serializers.IntegerField(min_value=1, max_value=MAX_DB_ID)

    class OutputSerializer(serializers.Serializer):
        """Класс, представляющий расширенные данные брони в карточке"""

        class ResourceSerializer(BookingResourceSerializer):
            """Класс, дополняющий данные ресурса вместимостью и доступностью"""

            capacity = serializers.IntegerField()
            is_active = serializers.BooleanField()

        id = serializers.IntegerField()
        client = BookingPersonSerializer(source="user")
        resource = ResourceSerializer()
        provider = BookingPersonSerializer(source="resource.manager", allow_null=True)
        period = BookingPeriodSerializer(source="*")
        guests = serializers.IntegerField()
        status = serializers.CharField()
        created_at = serializers.DateTimeField()
        updated_at = serializers.DateTimeField()

    def get(self, request: Request, booking_id: str) -> Response:
        """Метод, возвращающий расширенные данные выбранной брони"""

        serializer = self.InputSerializer(data={"id": booking_id})
        serializer.is_valid(raise_exception=True)
        booking = booking_get(booking_id=serializer.validated_data["id"])
        if booking is None:
            raise NotFound()
        return Response(self.OutputSerializer(booking).data)


class ListingListApi(APIView):
    """Класс, возвращающий администратору список объявлений"""

    permission_classes = [IsAdminRole]

    class InputSerializer(PaginationInputSerializer):
        """Класс, проверяющий фильтры и параметры страницы объявлений"""

        status = serializers.ChoiceField(choices=ResourceStatus.choices, required=False)
        moderation_status = serializers.ChoiceField(
            choices=ModerationStatus.choices, required=False
        )
        category = serializers.ChoiceField(choices=ResourceKind.choices, required=False)
        provider = serializers.IntegerField(min_value=1, max_value=MAX_DB_ID, required=False)
        search = serializers.CharField(allow_blank=True, max_length=255, default="")

    class OutputSerializer(serializers.ModelSerializer):
        """Класс, представляющий объявление в административном списке"""

        title = serializers.CharField(source="name", read_only=True)
        category = serializers.CharField(source="kind", read_only=True)
        provider = serializers.IntegerField(source="manager_id", read_only=True, allow_null=True)

        class Meta:
            """Класс, задающий поля объявления в ответе"""

            model = Resource
            fields = (
                "id",
                "title",
                "category",
                "provider",
                "status",
                "moderation_status",
                "created_at",
            )
            read_only_fields = fields

    def get(self, request: Request) -> Response:
        """Метод, возвращающий страницу объявлений с проверенными фильтрами"""

        query = self.InputSerializer(data=request.query_params.dict())
        query.is_valid(raise_exception=True)
        params = query.validated_data
        page = params.pop("page")
        page_size = params.pop("page_size")
        return Response(
            paginated_response_data(
                queryset=resource_list(**params),
                serializer_class=self.OutputSerializer,
                page=page,
                page_size=page_size,
            )
        )


class CatalogListingListApi(APIView):
    """Класс, возвращающий клиентский каталог объявлений, доступных для бронирования"""

    permission_classes = [IsAuthenticated]

    class InputSerializer(PaginationInputSerializer):
        """Класс, проверяющий фильтры и параметры страницы каталога"""

        category = serializers.ChoiceField(choices=ResourceKind.choices, required=False)
        search = serializers.CharField(allow_blank=True, max_length=255, default="")

    class OutputSerializer(serializers.ModelSerializer):
        """Класс, представляющий объявление в клиентском каталоге"""

        title = serializers.CharField(source="name", read_only=True)
        category = serializers.CharField(source="kind", read_only=True)

        class Meta:
            """Класс, задающий поля объявления для клиентского каталога"""

            model = Resource
            fields = ("id", "title", "category", "capacity")
            read_only_fields = fields

    def get(self, request: Request) -> Response:
        """Метод, возвращающий страницу клиентского каталога"""

        query = self.InputSerializer(data=request.query_params.dict())
        query.is_valid(raise_exception=True)
        params = query.validated_data
        return Response(
            paginated_response_data(
                queryset=catalog_resource_list(
                    category=params.get("category"), search=params["search"]
                ),
                serializer_class=self.OutputSerializer,
                page=params["page"],
                page_size=params["page_size"],
            )
        )


class ProviderListingListApi(APIView):
    """Класс, возвращающий менеджеру свои объявления, а администратору все"""

    permission_classes = [IsResourceManager]
    InputSerializer = CatalogListingListApi.InputSerializer

    class OutputSerializer(CatalogListingListApi.OutputSerializer):
        """Класс, представляющий объявление со статусом и причиной отклонения"""

        class Meta(CatalogListingListApi.OutputSerializer.Meta):
            """Класс, задающий поля объявления для поставщика"""

            fields = CatalogListingListApi.OutputSerializer.Meta.fields + (
                "is_active",
                "status",
                "moderation_status",
                "rejection_reason",
            )
            read_only_fields = fields

    def get(self, request: Request) -> Response:
        """Метод, возвращающий страницу объявлений текущего поставщика"""

        query = self.InputSerializer(data=request.query_params.dict())
        query.is_valid(raise_exception=True)
        params = query.validated_data
        return Response(
            paginated_response_data(
                queryset=resource_list(
                    provider=None if request.user.role == Role.ADMIN else request.user.pk,
                    category=params.get("category"),
                    search=params["search"],
                ),
                serializer_class=self.OutputSerializer,
                page=params["page"],
                page_size=params["page_size"],
            )
        )


class ObjectIdSerializer(serializers.Serializer):
    """Класс, проверяющий идентификатор объекта из адреса запроса"""

    id = serializers.IntegerField(min_value=1, max_value=MAX_DB_ID)


def _object_id(value: str) -> int:
    """Функция, возвращающая проверенный идентификатор из адреса запроса"""

    serializer = ObjectIdSerializer(data={"id": value})
    serializer.is_valid(raise_exception=True)
    return serializer.validated_data["id"]


class CategoryListApi(APIView):
    """Класс, предоставляющий список категорий администратору"""

    permission_classes = [IsAdminRole]

    class InputSerializer(PaginationInputSerializer):
        """Класс, проверяющий параметры поиска и пагинации категорий"""

        search = serializers.CharField(max_length=255, allow_blank=True, default="")

    class OutputSerializer(serializers.ModelSerializer):
        """Класс, представляющий категорию в ответе API"""

        class Meta:
            """Класс, задающий поля категории в ответе"""

            model = Category
            fields = ("id", "name", "slug", "description", "is_active")
            read_only_fields = fields

    def get(self, request: Request) -> Response:
        """Метод, возвращающий страницу категорий с поиском"""

        query = self.InputSerializer(data=request.query_params.dict())
        query.is_valid(raise_exception=True)
        params = query.validated_data
        return Response(
            paginated_response_data(
                queryset=category_list(search=params["search"]),
                serializer_class=self.OutputSerializer,
                page=params["page"],
                page_size=params["page_size"],
            )
        )


class CategoryCreateApi(APIView):
    """Класс, создающий категорию по запросу администратора"""

    permission_classes = [IsAdminRole]

    class InputSerializer(serializers.Serializer):
        """Класс, проверяющий свойства создаваемой категории"""

        name = serializers.CharField(max_length=255)
        slug = serializers.SlugField(max_length=255)
        description = serializers.CharField(allow_blank=True, default="")
        is_active = serializers.BooleanField(default=True)

    class OutputSerializer(CategoryListApi.OutputSerializer):
        """Класс, представляющий созданную категорию"""

    def post(self, request: Request) -> Response:
        """Метод, создающий категорию с проверенными свойствами"""

        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        category = category_create(**serializer.validated_data)
        return Response(self.OutputSerializer(category).data, status=status.HTTP_201_CREATED)


class CategoryDetailApi(APIView):
    """Класс, предоставляющий просмотр категории"""

    permission_classes = [IsAdminRole]

    class InputSerializer(ObjectIdSerializer):
        """Класс, проверяющий идентификатор запрошенной категории"""

    class OutputSerializer(CategoryListApi.OutputSerializer):
        """Класс, представляющий запрошенную категорию"""

    def get(self, request: Request, category_id: str) -> Response:
        """Метод, возвращающий карточку категории"""

        serializer = self.InputSerializer(data={"id": category_id})
        serializer.is_valid(raise_exception=True)
        category = category_get(category_id=serializer.validated_data["id"])
        if category is None:
            raise NotFound()
        return Response(self.OutputSerializer(category).data)


class CategoryUpdateApi(APIView):
    """Класс, изменяющий категорию по запросу администратора"""

    permission_classes = [IsAdminRole]

    class InputSerializer(CategoryCreateApi.InputSerializer):
        """Класс, проверяющий изменяемые свойства категории"""

    class OutputSerializer(CategoryListApi.OutputSerializer):
        """Класс, представляющий изменённую категорию"""

    def patch(self, request: Request, category_id: str) -> Response:
        """Метод, изменяющий только переданные свойства категории"""

        serializer = self.InputSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        try:
            category = category_update(
                category_id=_object_id(category_id), **serializer.validated_data
            )
        except Category.DoesNotExist as exc:
            raise NotFound() from exc
        return Response(self.OutputSerializer(category).data)


class CategoryDeleteApi(APIView):
    """Класс, удаляющий категорию по запросу администратора"""

    permission_classes = [IsAdminRole]

    class InputSerializer(ObjectIdSerializer):
        """Класс, проверяющий идентификатор удаляемой категории"""

    def delete(self, request: Request, category_id: str) -> Response:
        """Метод, удаляющий неиспользуемую категорию"""

        serializer = self.InputSerializer(data={"id": category_id})
        serializer.is_valid(raise_exception=True)
        try:
            category_delete(category_id=serializer.validated_data["id"])
        except Category.DoesNotExist as exc:
            raise NotFound() from exc
        return Response(status=status.HTTP_204_NO_CONTENT)


class ReferenceListApi(APIView):
    """Класс, предоставляющий список значений справочников"""

    permission_classes = [IsAdminRole]

    class InputSerializer(PaginationInputSerializer):
        """Класс, проверяющий тип справочника и параметры страницы"""

        type = serializers.ChoiceField(
            source="reference_type", choices=ReferenceType.choices, required=False
        )

    class OutputSerializer(serializers.ModelSerializer):
        """Класс, представляющий значение справочника в ответе API"""

        class Meta:
            """Класс, задающий поля значения справочника в ответе"""

            model = Reference
            fields = ("id", "type", "value", "is_active")
            read_only_fields = fields

    def get(self, request: Request) -> Response:
        """Метод, возвращающий страницу значений с фильтром по типу справочника"""

        query = self.InputSerializer(data=request.query_params.dict())
        query.is_valid(raise_exception=True)
        params = query.validated_data
        return Response(
            paginated_response_data(
                queryset=reference_list(reference_type=params.get("reference_type")),
                serializer_class=self.OutputSerializer,
                page=params["page"],
                page_size=params["page_size"],
            )
        )


class ReferenceCreateApi(APIView):
    """Класс, создающий значение справочника по запросу администратора"""

    permission_classes = [IsAdminRole]

    class InputSerializer(serializers.Serializer):
        """Класс, проверяющий свойства создаваемого значения справочника"""

        type = serializers.ChoiceField(source="reference_type", choices=ReferenceType.choices)
        value = serializers.CharField(max_length=255)
        is_active = serializers.BooleanField(default=True)

    class OutputSerializer(ReferenceListApi.OutputSerializer):
        """Класс, представляющий созданное значение справочника"""

    def post(self, request: Request) -> Response:
        """Метод, создающий значение справочника с проверенными свойствами"""

        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        reference = reference_create(**serializer.validated_data)
        return Response(self.OutputSerializer(reference).data, status=status.HTTP_201_CREATED)


class ReferenceUpdateApi(APIView):
    """Класс, изменяющий значение справочника по запросу администратора"""

    permission_classes = [IsAdminRole]

    class InputSerializer(ReferenceCreateApi.InputSerializer):
        """Класс, проверяющий изменяемые свойства значения справочника"""

    class OutputSerializer(ReferenceListApi.OutputSerializer):
        """Класс, представляющий изменённое значение справочника"""

    def patch(self, request: Request, reference_id: str) -> Response:
        """Метод, изменяющий переданные свойства значения справочника"""

        serializer = self.InputSerializer(data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        try:
            reference = reference_update(
                reference_id=_object_id(reference_id), **serializer.validated_data
            )
        except Reference.DoesNotExist as exc:
            raise NotFound() from exc
        return Response(self.OutputSerializer(reference).data)


class ReferenceDeleteApi(APIView):
    """Класс, удаляющий значение справочника по запросу администратора"""

    permission_classes = [IsAdminRole]

    class InputSerializer(ObjectIdSerializer):
        """Класс, проверяющий идентификатор удаляемого значения справочника"""

    def delete(self, request: Request, reference_id: str) -> Response:
        """Метод, удаляющий неиспользуемое значение справочника"""

        serializer = self.InputSerializer(data={"id": reference_id})
        serializer.is_valid(raise_exception=True)
        try:
            reference_delete(reference_id=serializer.validated_data["id"])
        except Reference.DoesNotExist as exc:
            raise NotFound() from exc
        return Response(status=status.HTTP_204_NO_CONTENT)


class ListingApproveApi(APIView):
    """Класс, одобряющий объявление по запросу администратора"""

    permission_classes = [IsAdminRole]

    class InputSerializer(ObjectIdSerializer):
        """Класс, проверяющий идентификатор одобряемого объявления"""

    class OutputSerializer(serializers.ModelSerializer):
        """Класс, представляющий статус объявления и данные о последнем решении"""

        class Meta:
            """Класс, задающий поля объявления после модерации"""

            model = Resource
            fields = ("id", "moderation_status", "rejection_reason", "moderated_at", "moderated_by")
            read_only_fields = fields

    def post(self, request: Request, resource_id: str) -> Response:
        """Метод, возвращающий объявление после одобрения"""

        serializer = self.InputSerializer(data={"id": resource_id})
        serializer.is_valid(raise_exception=True)
        resource = resource_approve(actor=request.user, resource_id=serializer.validated_data["id"])
        return Response(self.OutputSerializer(resource).data)


class ListingHideApi(APIView):
    """Класс, скрывающий объявление по запросу администратора"""

    permission_classes = [IsAdminRole]

    class InputSerializer(ObjectIdSerializer):
        """Класс, проверяющий идентификатор скрываемого объявления"""

    class OutputSerializer(ListingApproveApi.OutputSerializer):
        """Класс, представляющий скрытое объявление"""

    def post(self, request: Request, resource_id: str) -> Response:
        """Метод, возвращающий объявление после скрытия"""

        serializer = self.InputSerializer(data={"id": resource_id})
        serializer.is_valid(raise_exception=True)
        resource = resource_hide(actor=request.user, resource_id=serializer.validated_data["id"])
        return Response(self.OutputSerializer(resource).data)


class StrictCharField(serializers.CharField):
    """Класс, поля которого принимают только строки без приведения чисел к тексту"""

    def to_internal_value(self, data: object) -> str:
        """Метод, отклоняющий значения, которые не являются строкой"""

        if not isinstance(data, str):
            self.fail("invalid")
        return super().to_internal_value(data)


class ListingRejectApi(APIView):
    """Класс, отклоняющий объявление с причиной по запросу администратора"""

    permission_classes = [IsAdminRole]

    class InputSerializer(serializers.Serializer):
        """Класс, проверяющий обязательную текстовую причину отклонения"""

        rejection_reason = StrictCharField(max_length=REJECTION_REASON_MAX_LENGTH)

    class OutputSerializer(ListingApproveApi.OutputSerializer):
        """Класс, представляющий отклонённое объявление"""

    def post(self, request: Request, resource_id: str) -> Response:
        """Метод, проверяющий объявление и причину и возвращающий объявление после отклонения"""

        resource_pk = _object_id(resource_id)
        if resource_get(resource_id=resource_pk) is None:
            raise NotFound()
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        resource = resource_reject(
            actor=request.user, resource_id=resource_pk, **serializer.validated_data
        )
        return Response(self.OutputSerializer(resource).data)

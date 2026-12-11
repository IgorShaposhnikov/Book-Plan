from datetime import datetime

from django.utils import timezone
from rest_framework import serializers, status
from rest_framework.request import Request
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import IsManagerRole
from apps.bookings.availability_services import (
    availability_block_create,
    availability_block_delete,
    availability_schedule_get,
    availability_schedule_replace,
)
from apps.bookings.models import Weekday
from apps.common.pagination import MAX_DB_ID


class ResourceIdSerializer(serializers.Serializer):
    """Проверяет идентификатор ресурса из URL."""

    resource_id = serializers.IntegerField(min_value=1, max_value=MAX_DB_ID)


class BlockIdSerializer(ResourceIdSerializer):
    """Проверяет идентификаторы ресурса и блокировки."""

    block_id = serializers.IntegerField(min_value=1, max_value=MAX_DB_ID)


class AvailabilityRuleSerializer(serializers.Serializer):
    """Представляет один рабочий интервал в пределах дня недели."""

    weekday = serializers.ChoiceField(choices=Weekday.values)
    start_time = serializers.TimeField()
    end_time = serializers.TimeField()


class ScheduleApi(APIView):
    """Предоставляет владельцу чтение и полную замену расписания."""

    permission_classes = [IsManagerRole]

    class InputSerializer(serializers.Serializer):
        """Принимает список правил еженедельного расписания."""

        rules = AvailabilityRuleSerializer(many=True)

    def get(self, request: Request, resource_id: str) -> Response:
        """Возвращает правила в порядке дня недели и времени начала."""

        ids = ResourceIdSerializer(data={"resource_id": resource_id})
        ids.is_valid(raise_exception=True)
        rules = availability_schedule_get(actor=request.user, **ids.validated_data)
        return Response({"rules": AvailabilityRuleSerializer(rules, many=True).data})

    def put(self, request: Request, resource_id: str) -> Response:
        """Полностью заменяет расписание указанного ресурса."""

        ids = ResourceIdSerializer(data={"resource_id": resource_id})
        ids.is_valid(raise_exception=True)
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        rules = availability_schedule_replace(
            actor=request.user, **ids.validated_data, **serializer.validated_data
        )
        return Response({"rules": AvailabilityRuleSerializer(rules, many=True).data})


class OffsetDateTimeField(serializers.DateTimeField):
    """Требует явное смещение до преобразования даты в часовой пояс проекта."""

    def enforce_timezone(self, value: datetime) -> datetime:
        if timezone.is_naive(value):
            raise serializers.ValidationError("Dates must include a timezone.")

        return super().enforce_timezone(value)


class BlockCreateApi(APIView):
    """Создаёт разовый интервал недоступности ресурса."""

    permission_classes = [IsManagerRole]

    class InputSerializer(serializers.Serializer):
        """Проверяет даты и причину блокировки."""

        start_at = OffsetDateTimeField()
        end_at = OffsetDateTimeField()
        reason = serializers.CharField(required=False, allow_blank=True, default="")

    class OutputSerializer(InputSerializer):
        """Возвращает созданную блокировку с её идентификатором."""

        id = serializers.IntegerField(read_only=True)

    def post(self, request: Request, resource_id: str) -> Response:
        """Создаёт блокировку для ресурса владельца."""

        ids = ResourceIdSerializer(data={"resource_id": resource_id})
        ids.is_valid(raise_exception=True)
        serializer = self.InputSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        block = availability_block_create(
            actor=request.user, **ids.validated_data, **serializer.validated_data
        )
        return Response(self.OutputSerializer(block).data, status=status.HTTP_201_CREATED)


class BlockDeleteApi(APIView):
    """Удаляет блокировку выбранного ресурса."""

    permission_classes = [IsManagerRole]

    def delete(self, request: Request, resource_id: str, block_id: str) -> Response:
        """Удаляет блокировку владельца и возвращает 204."""

        ids = BlockIdSerializer(data={"resource_id": resource_id, "block_id": block_id})
        ids.is_valid(raise_exception=True)
        availability_block_delete(actor=request.user, **ids.validated_data)
        return Response(status=status.HTTP_204_NO_CONTENT)

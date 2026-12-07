from django.conf import settings
from django.contrib.postgres.constraints import ExclusionConstraint
from django.contrib.postgres.fields import DateTimeRangeField, RangeBoundary, RangeOperators
from django.db import models
from django.db.models import F, Q

from apps.accounts.models import Role
from apps.common.models import BaseModel


class ResourceKind(models.TextChoices):
    """Класс, перечисляющий виды ресурсов, которые можно забронировать"""

    UNIVERSITY_ROOM = "UNIVERSITY_ROOM", "Помещение университета"
    RESTAURANT_TABLE = "RESTAURANT_TABLE", "Столик ресторана"
    HOTEL_ROOM = "HOTEL_ROOM", "Номер отеля"


REJECTION_REASON_MAX_LENGTH = 1000


class ModerationStatus(models.TextChoices):
    """Класс, перечисляющий этапы модерации объявления: ожидание, одобрение, отказ, скрытие"""

    PENDING = "PENDING", "На модерации"
    APPROVED = "APPROVED", "Одобрено"
    REJECTED = "REJECTED", "Отклонено"
    HIDDEN = "HIDDEN", "Скрыто"


class BookingStatus(models.TextChoices):
    """Класс, перечисляющий состояния брони: действует, отменена, завершена"""

    CONFIRMED = "CONFIRMED", "Подтверждено"
    CANCELLED = "CANCELLED", "Отменено"
    COMPLETED = "COMPLETED", "Завершено"


class ResourceStatus(models.TextChoices):
    """Класс, перечисляющий состояния объявления в его жизненном цикле"""

    ACTIVE = "ACTIVE", "Действующее"
    ARCHIVED = "ARCHIVED", "Архивное"


class TsTzRange(models.Func):
    """Класс, склеивающий начало и конец брони в один отрезок времени PostgreSQL"""

    function = "TSTZRANGE"
    output_field = DateTimeRangeField()


class Category(BaseModel):
    """Класс, описывающий категорию объявлений"""

    name = models.CharField(max_length=255)
    slug = models.SlugField(max_length=255, unique=True)
    description = models.TextField(blank=True, default="")
    is_active = models.BooleanField(default=True)

    class Meta:
        """Класс, задающий ограничения и порядок категорий"""

        ordering = ("name", "pk")
        constraints = [
            models.CheckConstraint(condition=Q(name__regex=r"\S"), name="category_name_not_blank"),
        ]

    def __str__(self) -> str:
        """Метод, возвращающий название категории"""

        return self.name


class ReferenceType(models.TextChoices):
    """Класс, перечисляющий допустимые типы базовых справочников"""

    LOCATION_TYPE = "location_type", "Тип помещения"
    EQUIPMENT_UNIT = "equipment_unit", "Единица оборудования"


class Reference(BaseModel):
    """Класс, описывающий значение базового справочника"""

    type = models.CharField(max_length=64, db_index=True, choices=ReferenceType.choices)
    value = models.CharField(max_length=255)
    is_active = models.BooleanField(default=True)

    class Meta:
        """Класс, задающий ограничения и порядок значений справочников"""

        ordering = ("type", "value", "pk")
        constraints = [
            models.UniqueConstraint(fields=("type", "value"), name="reference_type_value_unique"),
            models.CheckConstraint(
                condition=Q(type__in=ReferenceType.values), name="reference_type_valid"
            ),
            models.CheckConstraint(condition=Q(type__regex=r"\S"), name="reference_type_not_blank"),
            models.CheckConstraint(
                condition=Q(value__regex=r"\S"), name="reference_value_not_blank"
            ),
        ]

    def __str__(self) -> str:
        """Метод, возвращающий значение справочника"""

        return self.value


class Resource(BaseModel):
    """Класс, описывающий ресурс для бронирования: аудиторию, столик или номер"""

    kind = models.CharField(max_length=32, choices=ResourceKind.choices)
    name = models.CharField(max_length=255)
    capacity = models.PositiveIntegerField()
    is_active = models.BooleanField(default=True)
    category = models.ForeignKey(
        Category,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="resources",
    )
    status = models.CharField(
        max_length=16, choices=ResourceStatus.choices, default=ResourceStatus.ACTIVE
    )
    references = models.ManyToManyField(Reference, blank=True, related_name="resources")
    manager = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="managed_resources",
        limit_choices_to={"role": Role.MANAGER},
    )
    moderation_status = models.CharField(
        max_length=16, choices=ModerationStatus.choices, default=ModerationStatus.PENDING
    )
    rejection_reason = models.TextField(blank=True, default="")
    moderated_at = models.DateTimeField(null=True, blank=True)
    moderated_by = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        related_name="moderated_resources",
        limit_choices_to={"role": Role.ADMIN},
    )

    class Meta:
        """Класс, задающий правила таблицы ресурсов, которые проверяет сама база данных

        Существующие и автоматически одобренные объявления могут не иметь модератора
        """

        constraints = [
            models.CheckConstraint(
                condition=Q(kind__in=ResourceKind.values), name="resource_kind_valid"
            ),
            models.CheckConstraint(condition=Q(capacity__gte=1), name="resource_capacity_gte_1"),
            models.CheckConstraint(
                condition=Q(moderation_status__in=ModerationStatus.values),
                name="resource_moderation_status_valid",
            ),
            models.CheckConstraint(
                condition=(
                    Q(moderation_status=ModerationStatus.REJECTED, rejection_reason__regex=r"\S")
                    | (~Q(moderation_status=ModerationStatus.REJECTED) & Q(rejection_reason=""))
                ),
                name="resource_rejection_reason_valid",
            ),
            models.CheckConstraint(
                condition=(
                    Q(
                        moderation_status=ModerationStatus.PENDING,
                        moderated_at__isnull=True,
                        moderated_by__isnull=True,
                    )
                    | (
                        ~Q(moderation_status=ModerationStatus.PENDING)
                        & Q(moderated_at__isnull=False, moderated_by__isnull=False)
                    )
                    | Q(
                        moderation_status__in=[ModerationStatus.APPROVED, ModerationStatus.HIDDEN],
                        moderated_at__isnull=True,
                        moderated_by__isnull=True,
                    )
                ),
                name="resource_moderation_details_valid",
            ),
            models.CheckConstraint(
                condition=Q(status__in=ResourceStatus.values), name="resource_status_valid"
            ),
        ]

    def __str__(self) -> str:
        """Метод, возвращающий название ресурса"""

        return self.name


class ResourceModerationLog(BaseModel):
    """Класс, сохраняющий историю решений по объявлению"""

    resource_id = models.PositiveBigIntegerField()
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="listing_moderation_actions",
    )
    previous_status = models.CharField(max_length=16, choices=ModerationStatus.choices)
    moderation_status = models.CharField(max_length=16, choices=ModerationStatus.choices)
    rejection_reason = models.TextField(blank=True, default="")

    class Meta:
        """Класс, задающий порядок, индекс и допустимые статусы журнала модерации"""

        ordering = ("created_at", "pk")
        indexes = [
            models.Index(fields=("resource_id", "created_at"), name="resource_mod_log_resource_idx")
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(previous_status__in=ModerationStatus.values),
                name="resource_moderation_log_previous_status_valid",
            ),
            models.CheckConstraint(
                condition=Q(
                    moderation_status__in=[
                        ModerationStatus.APPROVED,
                        ModerationStatus.REJECTED,
                        ModerationStatus.HIDDEN,
                    ]
                ),
                name="resource_moderation_log_status_valid",
            ),
        ]

    def __str__(self) -> str:
        """Метод, возвращающий объявление и переход статуса модерации"""

        return f"{self.resource_id}: {self.previous_status} -> {self.moderation_status}"


class Booking(BaseModel):
    """Класс, описывающий бронь ресурса клиентом на отрезок времени"""

    resource = models.ForeignKey(Resource, on_delete=models.PROTECT, related_name="bookings")
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name="bookings"
    )
    start_at = models.DateTimeField()
    end_at = models.DateTimeField()
    guests = models.PositiveIntegerField()
    status = models.CharField(
        max_length=16, choices=BookingStatus.choices, default=BookingStatus.CONFIRMED
    )

    class Meta:
        """Класс, задающий правила таблицы броней, которые проверяет сама база данных"""

        constraints = [
            models.CheckConstraint(
                condition=Q(status__in=BookingStatus.values), name="booking_status_valid"
            ),
            models.CheckConstraint(
                condition=Q(end_at__gt=F("start_at")), name="booking_end_after_start"
            ),
            models.CheckConstraint(condition=Q(guests__gte=1), name="booking_guests_gte_1"),
            ExclusionConstraint(
                name="booking_no_overlap",
                expressions=[
                    ("resource", RangeOperators.EQUAL),
                    (TsTzRange("start_at", "end_at", RangeBoundary()), RangeOperators.OVERLAPS),
                ],
                condition=~Q(status=BookingStatus.CANCELLED),
            ),
        ]

    def __str__(self) -> str:
        """Метод, возвращающий ресурс и время начала брони"""

        return f"{self.resource} {self.start_at:%Y-%m-%d %H:%M}"


class ResourceActivationAction(models.TextChoices):
    """Класс, перечисляющий действия администратора над активностью ресурса"""

    ACTIVATED = "ACTIVATED", "Ресурс активирован"
    DEACTIVATED = "DEACTIVATED", "Ресурс деактивирован"


class ResourceActivationLog(BaseModel):
    """Класс, сохраняющий автора, действие, ресурс и время изменения активности ресурса"""

    resource_id = models.PositiveBigIntegerField(db_index=True)
    actor = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="resource_activation_actions",
    )
    action = models.CharField(max_length=16, choices=ResourceActivationAction.choices)

    class Meta:
        """Класс, ограничивающий допустимые действия в журнале активности ресурсов"""

        constraints = [
            models.CheckConstraint(
                condition=Q(action__in=ResourceActivationAction.values),
                name="resource_activation_action_valid",
            ),
        ]


class Weekday(models.IntegerChoices):
    """Дни недели в порядке datetime.weekday(): от понедельника до воскресенья."""

    MONDAY = 0, "Понедельник"
    TUESDAY = 1, "Вторник"
    WEDNESDAY = 2, "Среда"
    THURSDAY = 3, "Четверг"
    FRIDAY = 4, "Пятница"
    SATURDAY = 5, "Суббота"
    SUNDAY = 6, "Воскресенье"


class AvailabilityRule(BaseModel):
    """Повторяющийся еженедельный интервал доступности ресурса.

    Время задаётся в часовом поясе проекта. Интервал находится в пределах одного дня.
    """

    resource = models.ForeignKey(
        Resource, on_delete=models.CASCADE, related_name="availability_rules"
    )
    weekday = models.PositiveSmallIntegerField(choices=Weekday.choices)
    start_time = models.TimeField()
    end_time = models.TimeField()

    class Meta:
        """Ограничения и порядок интервалов еженедельного расписания."""

        ordering = ("weekday", "start_time", "end_time", "pk")
        constraints = [
            models.CheckConstraint(
                condition=Q(weekday__in=Weekday.values), name="availability_weekday_valid"
            ),
            models.CheckConstraint(
                condition=Q(end_time__gt=F("start_time")), name="availability_end_after_start"
            ),
            models.UniqueConstraint(
                fields=("resource", "weekday", "start_time", "end_time"),
                name="availability_rule_unique",
            ),
        ]

    def __str__(self) -> str:
        """Возвращает ресурс, день недели и рабочий интервал."""

        return f"{self.resource}: {self.get_weekday_display()} {self.start_time}–{self.end_time}"


class BlockedInterval(BaseModel):
    """Разовый интервал недоступности ресурса независимо от еженедельного расписания."""

    resource = models.ForeignKey(
        Resource, on_delete=models.CASCADE, related_name="blocked_intervals"
    )
    start_at = models.DateTimeField()
    end_at = models.DateTimeField()
    reason = models.TextField(blank=True, default="")

    class Meta:
        """Ограничения и порядок разовых блокировок."""

        ordering = ("start_at", "end_at", "pk")
        constraints = [
            models.CheckConstraint(
                condition=Q(end_at__gt=F("start_at")), name="blocked_interval_end_after_start"
            ),
        ]
        indexes = [
            models.Index(fields=("resource", "start_at"), name="blocked_resource_start_idx"),
        ]

    def __str__(self) -> str:
        """Возвращает ресурс и границы заблокированного периода."""

        return f"{self.resource}: {self.start_at:%Y-%m-%d %H:%M}–{self.end_at:%Y-%m-%d %H:%M}"

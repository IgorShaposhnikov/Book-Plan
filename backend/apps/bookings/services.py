from datetime import datetime

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.exceptions import NotFound, ValidationError

from apps.accounts.models import User
from apps.bookings.exceptions import (
    BookingConflict,
    BookingValidationError,
    CategoryInUse,
    ReferenceInUse,
    ResourceUnavailable,
)
from apps.bookings.models import (
    Booking,
    BookingStatus,
    Category,
    Reference,
    Resource,
    ResourceStatus,
)
from apps.bookings.selectors import bookable_resource_list


def _is_overlap_constraint_error(exc: IntegrityError) -> bool:
    """Функция, определяющая, что база данных отклонила запись из-за пересечения броней"""

    cause = exc.__cause__
    diag = getattr(cause, "diag", None)
    constraint_name = getattr(diag, "constraint_name", None)
    return constraint_name == "booking_no_overlap" or "booking_no_overlap" in str(exc)


def _booking_full_clean(*, booking: Booking) -> None:
    """Функция, проверяющая модель брони перед записью и превращающая ошибку в ошибку API"""

    try:
        booking.full_clean()
    except DjangoValidationError as exc:
        raise BookingValidationError("Booking data is invalid.") from exc


def booking_create(
    *, user: User, resource: Resource, start_at: datetime, end_at: datetime, guests: int
) -> Booking:
    """Функция, создающая подтверждённую бронь доступного ресурса без пересечений по времени"""

    if timezone.is_naive(start_at) or timezone.is_naive(end_at):
        raise BookingValidationError("Dates must include a timezone.")

    if start_at >= end_at:
        raise BookingValidationError("End time must be after start time.")

    if start_at <= timezone.now():
        raise BookingValidationError("Start time must be in the future.")

    if guests < 1:
        raise BookingValidationError("Guests must be at least 1.")

    try:
        with transaction.atomic():
            try:
                locked_resource = Resource.objects.select_for_update().get(pk=resource.pk)
            except Resource.DoesNotExist as exc:
                raise NotFound("Resource not found.") from exc

            if not bookable_resource_list().filter(pk=locked_resource.pk).exists():
                raise ResourceUnavailable("Resource is unavailable.")

            if guests > locked_resource.capacity:
                raise BookingValidationError(
                    "Guests exceed resource capacity.",
                    code="CAPACITY_EXCEEDED",
                )

            overlap_exists = (
                Booking.objects.filter(
                    resource=locked_resource,
                    start_at__lt=end_at,
                    end_at__gt=start_at,
                )
                .exclude(status=BookingStatus.CANCELLED)
                .exists()
            )

            if overlap_exists:
                raise BookingConflict("Resource is already booked for this time slot.")

            booking = Booking(
                resource=locked_resource,
                user=user,
                start_at=start_at,
                end_at=end_at,
                guests=guests,
                status=BookingStatus.CONFIRMED,
            )
            _booking_full_clean(booking=booking)
            booking.save()
            return booking
    except IntegrityError as exc:
        if _is_overlap_constraint_error(exc):
            raise BookingConflict("Resource is already booked for this time slot.") from exc
        raise


def booking_cancel(*, user: User, booking_id: int) -> Booking:
    """Функция, отменяющая действующую бронь её владельца"""

    with transaction.atomic():
        try:
            booking = (
                Booking.objects.select_for_update()
                .select_related("resource")
                .get(pk=booking_id, user=user)
            )
        except Booking.DoesNotExist as exc:
            raise NotFound("Booking not found.") from exc

        if booking.status == BookingStatus.CANCELLED:
            raise BookingConflict("Booking is already cancelled.", code="ALREADY_CANCELLED")

        if booking.status == BookingStatus.COMPLETED or booking.end_at <= timezone.now():
            raise BookingConflict(
                "Completed bookings cannot be cancelled.",
                code="BOOKING_COMPLETED",
            )

        booking.status = BookingStatus.CANCELLED
        _booking_full_clean(booking=booking)
        booking.save(update_fields=["status", "updated_at"])
        return booking


def _category_save(*, category: Category) -> Category:
    """Функция, сохраняющая категорию и обрабатывающая одновременное создание одинаковых slug"""

    category.slug = category.slug.lower()
    try:
        with transaction.atomic():
            category.full_clean()
            category.save()
    except IntegrityError as exc:
        constraint = getattr(getattr(exc.__cause__, "diag", None), "constraint_name", None)
        if constraint == f"{Category._meta.db_table}_slug_key":
            raise ValidationError({"slug": ["A category with this slug already exists."]}) from exc
        raise
    return category


def category_create(
    *, name: str, slug: str, description: str = "", is_active: bool = True
) -> Category:
    """Функция, создающая категорию с уникальным slug"""

    return _category_save(
        category=Category(name=name, slug=slug, description=description, is_active=is_active)
    )


@transaction.atomic
def category_update(*, category_id: int, **fields: object) -> Category:
    """Функция, изменяющая переданные свойства категории"""

    category = Category.objects.select_for_update().get(pk=category_id)
    for field in ("name", "slug", "description", "is_active"):
        if field in fields:
            setattr(category, field, fields[field])
    return _category_save(category=category)


@transaction.atomic
def category_delete(*, category_id: int) -> None:
    """Функция, удаляющая категорию при отсутствии неархивных объявлений"""

    category = Category.objects.select_for_update().get(pk=category_id)
    statuses = (
        category.resources.select_for_update().order_by("pk").values_list("status", flat=True)
    )
    count = sum(status != ResourceStatus.ARCHIVED for status in statuses)
    if count:
        raise CategoryInUse(
            f"Category is used by {count} non-archived listing(s). "
            "Archive these listings before deleting the category."
        )
    category.delete()


def _reference_save(*, reference: Reference) -> Reference:
    """Функция, сохраняющая значение справочника с проверкой уникальности при гонке"""

    try:
        with transaction.atomic():
            reference.full_clean()
            reference.save()
    except IntegrityError as exc:
        constraint = getattr(getattr(exc.__cause__, "diag", None), "constraint_name", None)
        if constraint == "reference_type_value_unique":
            raise ValidationError(
                {"value": ["This value already exists in the selected reference type."]}
            ) from exc
        raise
    return reference


def reference_create(*, reference_type: str, value: str, is_active: bool = True) -> Reference:
    """Функция, создающая значение указанного справочника"""

    return _reference_save(
        reference=Reference(type=reference_type, value=value, is_active=is_active)
    )


@transaction.atomic
def reference_update(*, reference_id: int, **fields: object) -> Reference:
    """Функция, изменяющая переданные свойства значения справочника"""

    reference = Reference.objects.select_for_update().get(pk=reference_id)
    if "reference_type" in fields:
        reference.type = fields["reference_type"]
    for field in ("value", "is_active"):
        if field in fields:
            setattr(reference, field, fields[field])
    return _reference_save(reference=reference)


@transaction.atomic
def reference_delete(*, reference_id: int) -> None:
    """Функция, удаляющая значение справочника при отсутствии связей с ресурсами"""

    reference = Reference.objects.select_for_update().get(pk=reference_id)
    count = reference.resources.count()
    if count:
        raise ReferenceInUse(
            f"Reference is used by {count} listing(s). Deactivate it with is_active=false."
        )
    reference.delete()

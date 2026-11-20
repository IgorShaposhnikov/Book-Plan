from datetime import date, datetime, time

from django.db.models import Q, QuerySet
from django.utils import timezone

from apps.bookings.models import Booking, Category, Reference, Resource


def resource_list(
    *,
    status: str | None = None,
    moderation_status: str | None = None,
    category: str | None = None,
    provider: int | None = None,
    search: str = "",
) -> QuerySet[Resource]:
    """Функция, выбирающая объявления по фильтрам в порядке даты создания"""

    resources = Resource.objects.order_by("-created_at", "-pk")
    if status is not None:
        resources = resources.filter(status=status)
    if moderation_status is not None:
        resources = resources.filter(moderation_status=moderation_status)
    if category is not None:
        resources = resources.filter(kind=category)
    if provider is not None:
        resources = resources.filter(manager_id=provider)
    if search:
        resources = resources.filter(name__icontains=search)

    return resources


def _day_start(*, day: date) -> datetime:
    """Функция, возвращающая начало указанного дня в часовом поясе проекта"""

    return timezone.make_aware(datetime.combine(day, time.min))


def booking_list(
    *,
    status: str | None = None,
    date_from: date | None = None,
    date_to: date | None = None,
    category: str | None = None,
    provider_id: int | None = None,
    client_id: int | None = None,
    ordering: str = "-created_at",
) -> QuerySet[Booking]:
    """Функция, выбирающая брони платформы по фильтрам и порядку сортировки

    Даты задают отрезок дней включительно: в выборку попадают брони, период которых
    хотя бы частично приходится на эти дни
    """

    bookings = Booking.objects.select_related("resource", "user")

    if status is not None:
        bookings = bookings.filter(status=status)

    if date_from is not None:
        bookings = bookings.filter(end_at__gt=_day_start(day=date_from))

    if date_to is not None:
        bookings = bookings.filter(start_at__date__lte=date_to)

    if category is not None:
        bookings = bookings.filter(resource__kind=category)

    if provider_id is not None:
        bookings = bookings.filter(resource__manager_id=provider_id)

    if client_id is not None:
        bookings = bookings.filter(user_id=client_id)

    secondary_ordering = "-id" if ordering.startswith("-") else "id"
    return bookings.order_by(ordering, secondary_ordering)


def booking_get(*, booking_id: int) -> Booking | None:
    """Функция, получающая бронь с клиентом, ресурсом и менеджером ресурса при её наличии"""

    return (
        Booking.objects.select_related("resource", "resource__manager", "user")
        .filter(pk=booking_id)
        .first()
    )


def category_list(*, search: str = "") -> QuerySet[Category]:
    """Функция, выбирающая категории с поиском и стабильным порядком сортировки"""

    categories = Category.objects.order_by("name", "pk")
    if search:
        categories = categories.filter(
            Q(name__icontains=search) | Q(slug__icontains=search) | Q(description__icontains=search)
        )
    return categories


def category_get(*, category_id: int) -> Category | None:
    """Функция, возвращающая категорию по идентификатору"""

    return Category.objects.filter(pk=category_id).first()


def reference_list(
    *, reference_type: str | None = None, page: int = 1, page_size: int = 20
) -> tuple[int, QuerySet[Reference]]:
    """Функция, возвращающая количество значений справочника и выбранную страницу"""

    references = Reference.objects.order_by("type", "value", "pk")
    if reference_type is not None:
        references = references.filter(type=reference_type)
    count = references.count()
    start = (page - 1) * page_size
    if start >= count:
        return count, references.none()
    return count, references[start : start + page_size]

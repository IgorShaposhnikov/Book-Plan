from django.core.paginator import EmptyPage, Paginator
from django.db.models import Q, QuerySet

from apps.accounts.models import Role
from apps.bookings.models import ModerationStatus, Resource


def _filter_resources(
    resources: QuerySet[Resource], *, category: str | None, search: str
) -> QuerySet[Resource]:
    """Функция, применяющая к объявлениям общие фильтры по категории и названию"""

    if category is not None:
        resources = resources.filter(kind=category)
    if search:
        resources = resources.filter(name__icontains=search)
    return resources


def _resource_page(
    resources: QuerySet[Resource], *, page: int, page_size: int
) -> tuple[int, QuerySet[Resource]]:
    """Функция, возвращающая количество объявлений и страницу, пустую за пределами диапазона"""

    paginator = Paginator(resources, page_size)
    try:
        return paginator.count, paginator.page(page).object_list
    except EmptyPage:
        return paginator.count, resources.none()


def resource_list(
    *,
    moderation_status: str | None = None,
    category: str | None = None,
    provider: int | None = None,
    is_active: bool | None = None,
    search: str = "",
    page: int = 1,
    page_size: int = 20,
) -> tuple[int, QuerySet[Resource]]:
    """Функция, возвращающая количество найденных объявлений и выбранную страницу"""

    resources = _filter_resources(
        Resource.objects.order_by("-created_at", "-pk"), category=category, search=search
    )
    if moderation_status is not None:
        resources = resources.filter(moderation_status=moderation_status)
    if provider is not None:
        resources = resources.filter(manager_id=provider)
    if is_active is not None:
        resources = resources.filter(is_active=is_active)
    return _resource_page(resources, page=page, page_size=page_size)


def bookable_resource_list() -> QuerySet[Resource]:
    """Функция, возвращающая активные одобренные объявления с действующим поставщиком"""

    has_active_provider = Q(manager__isnull=True) | Q(
        manager__is_active=True, manager__role=Role.MANAGER
    )
    return Resource.objects.filter(
        has_active_provider, moderation_status=ModerationStatus.APPROVED, is_active=True
    )


def catalog_resource_list(
    *,
    category: str | None = None,
    search: str = "",
    page: int = 1,
    page_size: int = 20,
) -> tuple[int, QuerySet[Resource]]:
    """Функция, возвращающая страницу объявлений каталога, доступных для бронирования"""

    resources = _filter_resources(
        bookable_resource_list().order_by("-created_at", "-pk"), category=category, search=search
    )
    return _resource_page(resources, page=page, page_size=page_size)

from rest_framework.permissions import BasePermission
from rest_framework.request import Request

from apps.accounts.models import Role, User
from apps.bookings.models import Booking, Resource


def resource_can_manage(*, user: User, resource: Resource) -> bool:
    """Функция, проверяющая право активного менеджера или администратора управлять ресурсом"""

    return bool(
        user.is_authenticated
        and user.is_active
        and (
            user.role == Role.ADMIN
            or (user.role == Role.MANAGER and resource.manager_id == user.pk)
        )
    )


class IsResourceManager(BasePermission):
    """Класс, разрешающий менеджеру доступ к своим ресурсам и броням, а администратору ко всем"""

    def has_permission(self, request: Request, view: object) -> bool:
        """Метод, допускающий в кабинет только активного менеджера или администратора"""

        user = request.user
        return bool(
            user.is_authenticated and user.is_active and user.role in (Role.MANAGER, Role.ADMIN)
        )

    def has_object_permission(
        self, request: Request, view: object, obj: Resource | Booking
    ) -> bool:
        """Метод, проверяющий владельца ресурса, в том числе для связанной с ним брони"""

        resource = obj.resource if isinstance(obj, Booking) else obj
        return resource_can_manage(user=request.user, resource=resource)

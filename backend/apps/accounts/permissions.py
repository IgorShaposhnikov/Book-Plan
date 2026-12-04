from rest_framework.permissions import BasePermission
from rest_framework.request import Request

from apps.accounts.models import Role


class HasActiveRole(BasePermission):
    """Класс, разрешающий доступ активному аутентифицированному пользователю с ролью из подкласса"""

    required_role: Role

    def has_permission(self, request: Request, view: object) -> bool:
        """Метод, проверяющий роль и состояние пользователя для защищённого запроса"""

        user = request.user
        return bool(user.is_authenticated and user.is_active and user.role == self.required_role)


class IsAdminRole(HasActiveRole):
    """Класс, разрешающий доступ активному администратору"""

    required_role = Role.ADMIN


class IsManagerRole(HasActiveRole):
    """Класс, разрешающий доступ активному менеджеру ресурса"""

    required_role = Role.MANAGER

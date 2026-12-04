from rest_framework.exceptions import APIException


class SelfAdminDemotionForbidden(APIException):
    """Класс, сообщающий о запрете администратору снимать роль администратора с самого себя"""

    status_code = 403
    default_detail = "An administrator cannot remove the administrator role from themselves."
    default_code = "SELF_ADMIN_DEMOTION_FORBIDDEN"

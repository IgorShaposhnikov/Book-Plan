from rest_framework.exceptions import APIException


class BookingValidationError(APIException):
    """Класс, сообщающий о неверных данных брони: периоде, числе гостей или вместимости"""

    status_code = 400
    default_detail = "Invalid booking data."
    default_code = "INVALID_BOOKING"


class ResourceUnavailable(APIException):
    """Класс, сообщающий о том, что ресурс недоступен для бронирования"""

    status_code = 400
    default_detail = "Resource is unavailable for booking."
    default_code = "RESOURCE_UNAVAILABLE"


class BookingConflict(APIException):
    """Класс, сообщающий о конфликте брони: пересечении периодов или недопустимой отмене"""

    status_code = 409
    default_detail = "This time slot is already booked."
    default_code = "BOOKING_CONFLICT"


class CategoryInUse(APIException):
    """Класс, сообщающий об объявлениях, препятствующих удалению категории"""

    status_code = 409
    default_code = "CATEGORY_IN_USE"


class ReferenceInUse(APIException):
    """Класс, сообщающий об использовании значения справочника"""

    status_code = 409
    default_code = "REFERENCE_IN_USE"


class ResourceInUse(APIException):
    """Класс, сообщающий о бронях, препятствующих удалению ресурса"""

    status_code = 409
    default_detail = "A resource with bookings cannot be deleted. Archive it instead."
    default_code = "RESOURCE_IN_USE"


class ModerationStatusUnchanged(APIException):
    """Класс, сообщающий о повторном решении, не меняющем статус модерации объявления"""

    status_code = 409
    default_detail = "The listing already has the requested moderation status."
    default_code = "MODERATION_STATUS_UNCHANGED"

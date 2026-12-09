# Документация API

Базовый путь `/api/v1/`. Тела запросов и ответов в JSON, даты в ISO 8601 с часовым поясом.

## Аутентификация

HTTP Basic или сессия Django. Без действующей аутентификации API отвечает `403 UNAUTHORIZED`.

```bash
curl -u client:password http://localhost:8000/api/v1/listings/
```

Запросы с телом нужны с заголовком `Content-Type: application/json`. В сессии для `POST`, `PATCH`
и `DELETE` дополнительно требуется CSRF-токен.

## Роли

- `CLIENT`: каталог и свои брони
- `MANAGER`: каталог, свои брони, свои ресурсы и входящие брони
- `ADMIN`: каталог, свои брони, все ресурсы и входящие брони в `/provider/`, все методы `/admin/`

## Ошибки

Любая ошибка приходит в одном формате:

```json
{
  "code": "VALIDATION_ERROR",
  "message": "Invalid request data.",
  "details": {"guests": ["Ensure this value is greater than or equal to 1."]}
}
```

`details` заполняется только у `VALIDATION_ERROR`: ключ это поле запроса, значение это список
сообщений. Коды, общие для всех методов:

- `400 VALIDATION_ERROR`: неверные параметры, тело или `id`
- `403 UNAUTHORIZED`: нет действующей аутентификации
- `403 ACCESS_DENIED`: роль не подходит или учётная запись неактивна
- `404 NOT_FOUND`: объект не найден
- `405 METHOD_NOT_ALLOWED`: метод не поддерживается

## Пагинация

Все списки, кроме `GET /bookings/`, принимают `page` (с 1, по умолчанию 1) и `page_size`
(1–100, по умолчанию 20) и отвечают так:

```json
{"count": 42, "page": 1, "page_size": 20, "results": []}
```

За последней страницей `results` пуст, `count` остаётся точным.

## Сценарий бронирования

1. `GET /listings/`: выбрать объявление и взять его `id`.
2. `POST /bookings/`: забронировать период. Занятый период даёт `409 BOOKING_CONFLICT`.
3. `GET /bookings/`: найти бронь в своём списке.
4. `POST /bookings/{id}/cancel/`: отменить бронь и освободить период.

## Методы

- [Брони клиента](api-bookings.md): `/bookings/`, `/bookings/{id}/`, `/bookings/{id}/cancel/`
- [Каталог и объявления менеджера](api-listing-catalog.md): `/listings/`, `/provider/listings/`
- [Кабинет менеджера](api-manager-resources.md): CRUD `/provider/listings/`, входящие `/provider/bookings/`
- [Пользователи](api-admin-users.md): `/admin/users/`, `/admin/users/{id}/`, `block/`, `unblock/`, `role/`
- [Брони платформы](api-admin-bookings.md): `/admin/bookings/`, `/admin/bookings/{id}/`
- [Объявления](api-admin-listings.md): `/admin/listings/`
- [Модерация](api-admin-listing-moderation.md): `/admin/listings/{id}/approve/`, `reject/`, `hide/`
- [Категории](api-admin-categories.md): `/admin/categories/`, `/admin/categories/{id}/`
- [Справочники](api-admin-references.md): `/admin/references/`, `/admin/references/{id}/`

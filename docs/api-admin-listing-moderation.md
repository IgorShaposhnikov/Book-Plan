# Модерация объявлений

Методы доступны роли `ADMIN`. `id` берётся из [списка объявлений](api-admin-listings.md).

- `POST /admin/listings/{id}/approve/`: `APPROVED`
- `POST /admin/listings/{id}/reject/`: `REJECTED`, нужна причина
- `POST /admin/listings/{id}/hide/`: `HIDDEN`

## Отклонение

```bash
curl -u admin:password -X POST http://localhost:8000/api/v1/admin/listings/5/reject/ \
  -H "Content-Type: application/json" \
  -d '{"rejection_reason": "Неверный адрес"}'
```

Причина обязательна: строка до 1000 символов, пробелы по краям обрезаются, пустая не принимается.
Остальные методы тела не требуют.

## Ответ

У всех трёх методов одинаковый, код `200`:

```json
{
  "id": 5,
  "moderation_status": "REJECTED",
  "rejection_reason": "Неверный адрес",
  "moderated_at": "2026-12-01T10:00:00+03:00",
  "moderated_by": 1
}
```

После `approve` и `hide` `rejection_reason` пуст.

## Правила

- Из любого статуса можно перейти в любой другой.
- Каждое решение записывается в журнал `ResourceModerationLog` в одной транзакции с изменением:
  объявление, администратор, прежний и новый статус, причина, время.
- Для несуществующего `id` `reject` отвечает `404` при любом теле запроса.

## Ошибки

- `400 VALIDATION_ERROR`: `id` не положительное число до 2^63 − 1 или неверная причина
- `409 MODERATION_STATUS_UNCHANGED`: у объявления уже запрошенный статус, данные и журнал не меняются

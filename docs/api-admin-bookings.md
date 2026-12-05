# Брони платформы для администратора

Методы доступны роли `ADMIN` и только читают данные: `POST`, `PUT`, `PATCH`, `DELETE` дают `405`.

## Список

`GET /admin/bookings/`

- `status`: `CONFIRMED`, `CANCELLED` или `COMPLETED`
- `date_from`: `YYYY-MM-DD`: брони, закончившиеся после начала этого дня
- `date_to`: `YYYY-MM-DD`: брони, начавшиеся до конца этого дня
- `category`: `UNIVERSITY_ROOM`, `RESTAURANT_TABLE` или `HOTEL_ROOM`
- `provider`: `id` менеджера ресурса
- `client`: `id` клиента
- `ordering`: `-created_at` (по умолчанию), `created_at`, `start_at`, `-start_at`
- `page`, `page_size`: [пагинация](README.md#пагинация)

Пара `date_from` и `date_to` выбирает брони, которые хотя бы частично пришлись на эти дни.
Даты берутся в часовом поясе проекта, `date_from` не может быть позже `date_to`.

```json
{
  "count": 1,
  "page": 1,
  "page_size": 20,
  "results": [
    {
      "id": 12,
      "client": {"id": 8, "email": "client@example.com", "name": "Анна Петрова"},
      "resource": {"id": 1, "name": "Аудитория 101", "kind": "UNIVERSITY_ROOM"},
      "period": {
        "start_at": "2026-12-01T10:00:00+03:00",
        "end_at": "2026-12-01T12:00:00+03:00"
      },
      "status": "CONFIRMED",
      "created_at": "2026-11-20T09:15:00+03:00"
    }
  ]
}
```

`status` приходит в том виде, в каком хранится в базе.

## Карточка

`GET /admin/bookings/{id}/`

Дополняет элемент списка:

- `resource`: `capacity` и `is_active`
- `provider`: `id`, `email`, `name` менеджера или `null`
- `guests`: число гостей
- `updated_at`: время последнего изменения

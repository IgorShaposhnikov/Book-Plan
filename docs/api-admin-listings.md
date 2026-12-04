# Объявления для администратора

Метод доступен роли `ADMIN`. Объявление описывает ресурс: аудиторию, столик или номер.

## Список

`GET /admin/listings/`

Параметры необязательны и сочетаются.

- `status`: `ACTIVE` или `ARCHIVED`; без параметра возвращаются оба
- `moderation_status`: `PENDING`, `APPROVED`, `REJECTED` или `HIDDEN`
- `category`: `UNIVERSITY_ROOM`, `RESTAURANT_TABLE` или `HOTEL_ROOM`
- `provider`: `id` менеджера
- `search`: часть названия без учёта регистра
- `page`, `page_size`: [пагинация](README.md#пагинация)

Новые объявления идут первыми.

```json
{
  "count": 1,
  "page": 1,
  "page_size": 20,
  "results": [
    {
      "id": 5,
      "title": "Номер 12",
      "category": "HOTEL_ROOM",
      "provider": 7,
      "status": "ACTIVE",
      "moderation_status": "PENDING",
      "created_at": "2026-11-20T09:15:00+03:00"
    }
  ]
}
```

`provider` равен `null`, если менеджер не назначен. Решения по объявлению принимаются через
[модерацию](api-admin-listing-moderation.md).

# Каталог и объявления менеджера

Объявление описывает ресурс: аудиторию, столик или номер.

- `GET /listings/`: каталог для любого аутентифицированного пользователя
- `GET /provider/listings/`: собственные объявления, роль `MANAGER`

## Параметры

Общие для обоих методов.

- `category`: `UNIVERSITY_ROOM`, `RESTAURANT_TABLE` или `HOTEL_ROOM`
- `search`: часть названия без учёта регистра
- `page`, `page_size`: [пагинация](README.md#пагинация)

Новые объявления идут первыми.

## Каталог

`GET /listings/`

```bash
curl -u client:password "http://localhost:8000/api/v1/listings/?category=UNIVERSITY_ROOM&search=101"
```

В каталог попадают активные объявления с одобренной модерацией. Объявления заблокированного
менеджера и менеджера без роли `MANAGER` скрыты.

```json
{
  "count": 1,
  "page": 1,
  "page_size": 20,
  "results": [
    {"id": 1, "title": "Аудитория 101", "category": "UNIVERSITY_ROOM", "capacity": 30}
  ]
}
```

Забронировать можно только объявление из каталога, иначе `POST /bookings/` вернёт
`RESOURCE_UNAVAILABLE`.

## Объявления менеджера

`GET /provider/listings/`

Возвращает собственные объявления в любом статусе модерации, в том числе неактивные. К полям
каталога добавляются:

- `is_active`: активно ли объявление
- `status`: `ACTIVE` или `ARCHIVED`
- `moderation_status`: `PENDING`, `APPROVED`, `REJECTED` или `HIDDEN`
- `rejection_reason`: причина отклонения, заполнена у `REJECTED`

```json
{
  "id": 3,
  "title": "Лаборатория 2",
  "category": "UNIVERSITY_ROOM",
  "capacity": 12,
  "is_active": true,
  "status": "ACTIVE",
  "moderation_status": "REJECTED",
  "rejection_reason": "Неверный адрес"
}
```

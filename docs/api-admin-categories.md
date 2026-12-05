# Категории для администратора

Методы доступны роли `ADMIN`.

- `GET /admin/categories/`: список
- `POST /admin/categories/`: создание, `201`
- `GET /admin/categories/{id}/`: карточка
- `PATCH /admin/categories/{id}/`: изменение переданных полей
- `DELETE /admin/categories/{id}/`: удаление, `204`

## Объект категории

```json
{"id": 1, "name": "Помещения", "slug": "rooms", "description": "", "is_active": true}
```

- `id`: только чтение
- `name`: обязательное, до 255 символов
- `slug`: обязательный и уникальный, до 255 символов: латиница, цифры, `_`, `-`
- `description`: по умолчанию пустая строка
- `is_active`: по умолчанию `true`

`slug` хранится в нижнем регистре, поэтому `Rooms` и `rooms` считаются одним значением.

## Список

- `search`: часть названия, slug или описания без учёта регистра
- `page`, `page_size`: [пагинация](README.md#пагинация)

Категории отсортированы по названию, неактивные включены.

## Создание

```json
{"name": "Помещения", "slug": "Rooms"}
```

Повторный `slug` даёт `400 VALIDATION_ERROR`:

```json
{
  "code": "VALIDATION_ERROR",
  "message": "Invalid request data.",
  "details": {"slug": ["A category with this slug already exists."]}
}
```

## Удаление

Пока категорию используют объявления со `status`, отличным от `ARCHIVED` (неактивные тоже
считаются), удаление отклоняется с `409 CATEGORY_IN_USE` и числом таких объявлений. Сначала
архивируйте их: деактивация категории (`{"is_active": false}`) удалению не помогает.
У архивных объявлений после удаления `category_id` становится `null`.

## Ошибки

- `400 VALIDATION_ERROR`: неверные поля или повторный `slug`
- `409 CATEGORY_IN_USE`: остались неархивные объявления

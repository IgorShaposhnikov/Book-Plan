# API объявлений для администратора

`GET /api/v1/admin/listings/` доступен только активному пользователю с ролью `ADMIN`.
Объявления представлены моделью `Resource`.

| Параметр | Значение |
| --- | --- |
| `status` | Состояние объявления: `ACTIVE` или `ARCHIVED` |
| `moderation_status` | `PENDING`, `APPROVED`, `REJECTED` или `HIDDEN` |
| `category` | Вид ресурса: `UNIVERSITY_ROOM`, `RESTAURANT_TABLE`, `HOTEL_ROOM` |
| `provider` | Положительный идентификатор менеджера ресурса |
| `search` | Поиск без учёта регистра по названию |
| `page` | Номер страницы от 1, по умолчанию 1 |
| `page_size` | От 1 до 100 записей, по умолчанию 20 |

Фильтры можно сочетать. Без `status` возвращаются действующие и архивные объявления.
Категория в этом API соответствует `Resource.kind`. Сортировка — по дате создания
от новых к старым, при совпадении дат — по убыванию идентификатора.

Ответ `200` содержит `count`, `page`, `page_size`, `results`. Каждый элемент `results`
содержит `id`, `title`, `category`, `provider`, `status`, `moderation_status`, `created_at`.
`provider` равен `null`, если менеджер не назначен. Страница за пределами списка пустая.

Ошибки имеют общий формат `{"code": "...", "message": "...", "details": {}}`.
Неверные параметры дают `400 VALIDATION_ERROR`, отсутствие аутентификации —
`403 UNAUTHORIZED`, отсутствие активной роли администратора — `403 ACCESS_DENIED`.
Остальные HTTP-методы возвращают `405 METHOD_NOT_ALLOWED`.

Операция реализована классом `ListingListApi` в `apps.bookings.apis` с вложенными
сериализаторами запроса и ответа. `resource_list` возвращает `QuerySet`; разбиение
на страницы выполняет `apps.common.pagination.paginated_response_data`.

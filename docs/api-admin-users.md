# Пользователи для администратора

Методы доступны активному пользователю с ролью `ADMIN`.

## Список

`GET /admin/users/`

- `search`: поиск по email, логину и имени
- `role`: `CLIENT`, `MANAGER` или `ADMIN`; `PROVIDER` читается как `MANAGER`
- `is_active`: `true` или `false`
- `ordering`: `-created_at` (по умолчанию), `created_at`, `email`, `-email`
- `page`, `page_size`: [пагинация](README.md#пагинация)

```json
{
  "count": 1,
  "page": 1,
  "page_size": 20,
  "results": [
    {
      "id": 5,
      "email": "anna@example.com",
      "name": "Анна Петрова",
      "role": "MANAGER",
      "is_active": true,
      "created_at": "2026-11-01T12:00:00+03:00"
    }
  ]
}
```

В `name` попадает полное имя, а при его отсутствии логин.

## Карточка

`GET /admin/users/{id}/`

К полям списка добавляются `updated_at` и `last_login` (`null`, пока пользователь не входил).
Пароль не возвращается.

## Блокировка

- `POST /admin/users/{id}/block/`: отключить учётную запись
- `POST /admin/users/{id}/unblock/`: включить снова

```bash
curl -u admin:password -X POST http://localhost:8000/api/v1/admin/users/5/block/
```

Ответ `200`:

```json
{"id": 5, "is_active": false}
```

- Заблокировать себя или другого администратора нельзя.
- Повторное действие возвращает текущий статус и ничего не пишет в аудит.
- Реальное изменение попадает в `AuditLog` (исполнитель, действие, пользователь) в одной транзакции;
  журнал открыт в Django admin.

Заблокированный пользователь не входит в систему, а запросы по Basic или со старой сессией
получают `403 UNAUTHORIZED`. После разблокировки доступ возвращается.

## Смена роли

`PATCH /admin/users/{id}/role/`

```json
{"role": "MANAGER"}
```

Допустимы `CLIENT`, `MANAGER`, `ADMIN` в любом регистре и `PROVIDER` как синоним `MANAGER`.
Ответ `200`: `{"id": 5, "role": "MANAGER"}`.

- Та же роль возвращает `200` без записи в аудит.
- Изменение записывается в `AuditLog`: действие `CHANGE_ROLE`, `old_value`, `new_value`.
- Администратор не может снять роль `ADMIN` с себя; роль другого администратора менять можно.

## Ошибки

- `403 ACCESS_DENIED`: блокировка себя или другого администратора
- `403 SELF_ADMIN_DEMOTION_FORBIDDEN`: снятие роли `ADMIN` с себя

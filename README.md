# Book&Plan

[![CI](https://github.com/tadreebtech/Book-Plan/actions/workflows/ci.yml/badge.svg)](https://github.com/tadreebtech/Book-Plan/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.13-3776AB?logo=python&logoColor=white)
![Django](https://img.shields.io/badge/Django-5.2_LTS-092E20?logo=django&logoColor=white)
![React](https://img.shields.io/badge/React-19-61DAFB?logo=react&logoColor=black)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-18-4169E1?logo=postgresql&logoColor=white)

Платформа бронирования помещений университета, столиков ресторанов и номеров отелей
с ролями клиента, менеджера и администратора.

## Стек

- Backend: Python 3.13, Django 5.2 LTS, Django REST Framework
- Frontend: React 19, TypeScript, Vite, Vitest
- PostgreSQL 18, Docker Compose, GitHub Actions

## Быстрый старт

Нужны Docker и Docker Compose.

```bash
cp .env.example .env
docker compose up --build
docker compose exec backend python manage.py createsuperuser
```

Миграции применяются при старте контейнера. После запуска доступны:

- API: <http://localhost:8000/api/v1/>
- Django admin: <http://localhost:8000/admin/>

## Разработка

### Backend

Нужны Python 3.13 и [uv](https://docs.astral.sh/uv/). База работает в Docker, сервер на хосте,
поэтому в `.env` задайте `POSTGRES_HOST=localhost` (значение `db` годится только внутри Compose).

```bash
docker compose up -d db
cd backend
uv sync
uv run python manage.py migrate
uv run python manage.py runserver
```

Тесты, lint, форматирование и новая миграция, из `backend/`:

```bash
uv run pytest
uv run flake8 .
uv run black .
uv run python manage.py makemigrations <app>
```

Тесты требуют PostgreSQL: запрет пересечения броней держит exclusion constraint, которого нет в SQLite.

### Frontend

Нужны Node.js 24 (`frontend/.nvmrc`) и npm. Сейчас это лендинг на статических данных из
`frontend/src/data/`, к API он не обращается.

```bash
cd frontend
npm ci
npm run dev
```

Lint, форматирование, типы, тесты и сборка в `frontend/dist`, из `frontend/`:

```bash
npm run lint
npm run format
npm run format:check
npm run typecheck
npm test
npm run build
```

## Конфигурация

Настройки читаются из переменных окружения; значения процесса важнее `.env`.

Значения по умолчанию лежат в `.env.example`. Создайте `.env` копированием, а не вручную: пароль
`POSTGRES_PASSWORD` должен совпадать с тем, с которым создан том PostgreSQL.

```bash
cp .env.example .env
```

Переменные: `DJANGO_SECRET_KEY`, `DEBUG`, `DJANGO_ALLOWED_HOSTS`, `POSTGRES_DB`, `POSTGRES_USER`,
`POSTGRES_PASSWORD`, `POSTGRES_HOST`, `POSTGRES_PORT`.

`DJANGO_ALLOWED_HOSTS` принимает хосты через запятую. `POSTGRES_HOST` равен `localhost` при запуске
на хосте и `db` внутри Compose. Переменные `POSTGRES_*` читает и контейнер PostgreSQL.

## Структура

```text
Book-Plan/
├── backend/
│   ├── config/                 # настройки Django, urls
│   └── apps/
│       ├── common/             # BaseModel, формат ошибок, пагинация
│       ├── accounts/           # пользователи, роли, аудит
│       └── bookings/           # ресурсы, брони, категории, справочники, модерация
├── frontend/                   # React + TypeScript
├── docs/                       # документация API
├── .github/                    # CI и dependabot
├── docker-compose.yml          # разработка
└── docker-compose.prod.yml     # production
```

## Документация API

Базовый путь `/api/v1/`. Общие правила, формат ошибок и пагинация: [docs/README.md](docs/README.md).

- [Брони клиента](docs/api-bookings.md)
- [Каталог и объявления менеджера](docs/api-listing-catalog.md)
- [Ресурсы и входящие брони менеджера](docs/api-manager-resources.md)
- [Пользователи](docs/api-admin-users.md)
- [Брони платформы](docs/api-admin-bookings.md)
- [Объявления](docs/api-admin-listings.md)
- [Модерация](docs/api-admin-listing-moderation.md)
- [Категории](docs/api-admin-categories.md)
- [Справочники](docs/api-admin-references.md)

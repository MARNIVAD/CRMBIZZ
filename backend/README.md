# CRM_BIZZ — Customer Retention backend (FastAPI)

B2B SaaS для удержания клиентов (Telegram Mini App): мультитенантность, биллинг, рефералы.

Стек: FastAPI (async), SQLAlchemy 2.0 + asyncpg, Alembic, Pydantic v2, Celery + Redis, PostgreSQL 15.

## Запуск (Docker)

```bash
cd backend
cp .env.example .env
docker compose up --build        # или docker-compose up --build
```

Одна команда поднимает: `db` (postgres:15-alpine), `redis` (redis:7-alpine), `backend` (миграции `alembic upgrade head` + uvicorn), `worker` и `beat` (Celery).

- API: http://localhost:8000 · Swagger: http://localhost:8000/docs · Health: http://localhost:8000/health
- QR-картинки: `app/static/qr/{invoice_id}.png`, отдаются по `/static/qr/...`

Остановить: `docker compose down` (с удалением данных БД: `docker compose down -v`).

## Запуск без Docker

```bash
python -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env     # в DATABASE_URL/REDIS_URL замените хосты db/redis на localhost
alembic upgrade head
uvicorn app.main:app --reload
celery -A app.tasks.celery_app.celery_app worker --loglevel=info
```

## Тесты

```bash
pip install -r requirements-dev.txt   # + pytest, pytest-asyncio, httpx
pytest -q                             # юнит-тесты, БД не нужна
```

Сквозной smoke-тест (нужна мигрированная БД, `DATABASE_URL` указывает на неё; `TELEGRAM_ADMIN_ID=999` включает проверку роли admin):

```bash
alembic upgrade head
PYTHONPATH=. TELEGRAM_ADMIN_ID=999 python scripts/smoke.py
```

## Миграции

```bash
alembic revision --autogenerate -m "message"
alembic upgrade head
```

## Авторизация (заглушка)

- `X-Telegram-Init-Data` — валидируется по алгоритму Telegram (HMAC с `TELEGRAM_BOT_TOKEN`).
- В dev (`AUTH_STUB_ENABLED=true`) можно слать `X-Debug-Telegram-Id: <id>`. В production запрещено.
- Роли (таблица `users`): `business_owner`, `partner`, `admin`. Зависимости `require_business_owner` / `require_partner` / `require_admin` в `app/api/v1/dependencies.py`.
- `POST /businesses` создаёт бизнес и пользователя с ролью `business_owner`.
- Админ — аккаунт с Telegram ID из `TELEGRAM_ADMIN_ID`: запись `users` с ролью `admin` создаётся при его первом авторизованном запросе. Админ-эндпоинты (`/admin/*`) доступны только этой роли, а `admin_telegram_id` в теле должен совпадать с авторизованным админом.
- Публичный остаётся только `/health` (плюс `/webhooks/{provider}` для провайдеров и `/auth/telegram` для проверки initData).

Пример:

```bash
curl -X POST localhost:8000/api/v1/businesses -H 'Content-Type: application/json' \
  -H 'X-Debug-Telegram-Id: 111' -d '{"name": "My Cafe"}'
curl localhost:8000/api/v1/businesses/me -H 'X-Debug-Telegram-Id: 111'
```

## Платежи

- `bank_transfer_sber` (RUB): QR платёжных реквизитов ST00012 (читают банковские приложения РФ). Ссылки `qr.nspk.ru` выдаёт только НСПК для зарегистрированных мерчантов — их локально сгенерировать нельзя.
- `bank_transfer_vietnam` (VND): VietQR (EMV/NAPAS при числовом BIN в `VIETNAM_BANK_CODE`, иначе QR ссылки `img.vietqr.io`).
- `telegram_stars`, `cryptomus` — заглушки (HTTP 501).
- Цены в `app/services/billing_service.py` (`PRICES`) — плейсхолдеры, замените до запуска.
- Поток банковского перевода: `payments/create` → скрин (`upload_screenshot`) → `admin/verify_invoice` → Celery `activate_subscription`.

## Retention: QR, возвраты, CSV, ROI

| Эндпоинт | Доступ | Что делает |
|---|---|---|
| `POST /api/v1/qr/register` | публичный | Клиент отсканировал QR бизнеса: `{qr_token, telegram_id, first_name, last_name?}` → `{client_id, is_new, business_name, promo_code}`. Дедупликация по `(business, telegram_id)`: новый клиент (201, `source='qr_registration'`, свой `promo_code`) или обновление имени (200). Упирается в лимит тарифа (403 без раскрытия тарифа), `qr_token` бизнеса приходит в `GET /businesses/me`. |
| `POST /api/v1/returns/confirm` | business_owner | Ручное подтверждение возврата: `{client_id, check_amount, promo_code?}` → `{return_event_id, client_name, check_amount, returned_at}`. Чужой клиент даёт 404, сумма округляется до копеек, `promo_code` должен принадлежать этому клиенту. |
| `POST /api/v1/clients/upload-sales-csv` | business_owner | `multipart/form-data`, поле `file`: CSV `date,phone,amount` (заголовок обязателен, UTF-8, до 5 МБ и 5000 строк). Строка становится возвратом, если телефон однозначно найден, клиенту за 30 дней до чека отправляли сообщение (`sent`/`delivered`) и такого чека ещё нет. Остальное идёт в `skipped` с причиной, битые строки импорт не прерывают. Ответ: `{processed, matched, skipped, total_revenue, skipped_reasons, issues}`. |
| `GET /api/v1/returns/stats?period=7d\|30d\|90d` | business_owner | `{total_returns, total_revenue, avg_check, roi, returns_by_source, ...}` за скользящее окно по дате визита. `roi = выручка / стоимость тарифа за период` (цена за 30 дней пропорционально периоду, валюта последнего оплаченного счёта, по умолчанию RUB). На тарифе `free` стоимость равна 0, поэтому `roi = null`. |

Пример CSV:

```csv
date,phone,amount
2026-12-01,+7 (900) 111-22-33,1500.50
2026-12-02,79001112233,"1 250,50"
```

## Deployment

Требуется Docker с Compose v2. Все команды выполняются в каталоге `backend/`.

**1. Настроить окружение**

```bash
cp .env.example .env
```

Для продакшена обязательно измените в `.env`:

- `ENVIRONMENT=production`: приложение откажется стартовать с дефолтным `SECRET_KEY` или `AUTH_STUB_ENABLED=true`, а Swagger будет скрыт;
- `AUTH_STUB_ENABLED=false`;
- `SECRET_KEY`: `python -c "import secrets; print(secrets.token_urlsafe(48))"`;
- `TELEGRAM_BOT_TOKEN`, `TELEGRAM_ADMIN_ID`;
- `POSTGRES_PASSWORD` и тот же пароль в `DATABASE_URL`;
- `CORS_ORIGINS`: список origin вашего Mini App вместо `["*"]`;
- реквизиты платежей (`SBER_*`, `VIETNAM_*`).

**2. Собрать образ**

```bash
docker compose build
```

Двухстадийная сборка: `builder` ставит зависимости в venv из готовых бинарных wheel-пакетов (компилятор и `libpq-dev` не нужны: `asyncpg` не использует libpq, Pillow несёт свои библиотеки), `runtime` копирует только venv и код и запускается от непривилегированного пользователя.

**3. Запустить стек**

```bash
docker compose up -d
docker compose ps          # все сервисы должны быть healthy
curl localhost:8000/health
```

Сервисы: `db` (postgres:15-alpine, том `postgres_data`), `redis` (redis:7-alpine, том `redis_data`), `backend`, `worker`, `beat`. QR-картинки лежат в томе `qr_data`.

**4. Миграции**

`backend` выполняет `alembic upgrade head` при каждом старте. Вручную внутри контейнера:

```bash
docker compose exec backend alembic upgrade head      # применить
docker compose exec backend alembic current           # текущая ревизия (ожидается 0007)
docker compose exec backend alembic check             # модели и схема БД совпадают
```

**5. Обновление версии**

```bash
git pull && docker compose build && docker compose up -d
```

Миграция `0006` (уникальный индекс `(business_id, telegram_id)`) останавливается с понятным сообщением, если в `clients` уже есть дубли `telegram_id` в одном бизнесе: удалите или объедините их и перезапустите `backend`.

**6. Логи, остановка, данные**

```bash
docker compose logs -f backend worker
docker compose down          # данные сохраняются в томах
docker compose down -v       # ВНИМАНИЕ: удаляет БД, Redis и QR-картинки
```

**Перед публичным запуском:** замените плейсхолдерные цены `PRICES` в `app/services/billing_service.py`; поставьте reverse proxy с TLS перед `backend` (порты `db` и `redis` уже привязаны к `127.0.0.1`); добавьте rate limit на публичный `POST /qr/register`.

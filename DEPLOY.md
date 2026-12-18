# Деплой CRM_BIZZ на VPS

Сервер: Ubuntu 22.04, 1 CPU, 2 GB RAM + 2 GB swap, IP `83.141.68.53`.
На хосте: nginx, certbot, ufw, fail2ban, postgresql-client, docker + compose.
В docker-compose: PostgreSQL, Redis, backend, worker, beat, bot.
Фронтенд (Mini App) — статика, её отдаёт nginx с хоста.

> Домен `crmbizz.ru` пока в верификации. Везде стоит плейсхолдер. Когда домен будет подтверждён, замените его через `sed` во всех файлах (см. шаг 4).

---

## 1. Первоначальная настройка сервера (уже выполнено — для повторного развёртывания)

Под `root` на свежем сервере:

```bash
# Обновление системы
apt update && apt upgrade -y

# Swap 2 GB (обязательно при 2 GB RAM: сборка фронта и backend иначе падают по памяти)
fallocate -l 2G /swapfile
chmod 600 /swapfile
mkswap /swapfile
swapon /swapfile
echo '/swapfile none swap sw 0 0' >> /etc/fstab
echo 'vm.swappiness=10' >> /etc/sysctl.conf
sysctl -p

# Пакеты: nginx, certbot, клиент PostgreSQL (для бэкапов с хоста), защита
apt install -y nginx certbot python3-certbot-nginx postgresql-client git ufw fail2ban

# Firewall. OpenSSH — ПЕРВЫМ, иначе отрежете себе доступ по SSH.
ufw allow OpenSSH
ufw allow 80/tcp
ufw allow 443/tcp
ufw --force enable

# Убрать сайт nginx по умолчанию (свой конфиг ставится в шаге 3)
rm -f /etc/nginx/sites-enabled/default

# Docker: проверить, что установлен (compose v2)
docker --version
docker compose version
```

Fail2ban по умолчанию защищает SSH и уже работает после `apt install`. Проверка: `fail2ban-client status`.

---

## 2. Доставка кода на сервер

Выберите один вариант.

### Вариант A — `git clone` через deploy key (рекомендуется)

На сервере (под пользователем, от которого будете деплоить):

```bash
ssh-keygen -t ed25519 -C "crm-bizz-deploy" -f ~/.ssh/crm_bizz_deploy -N ""
cat ~/.ssh/crm_bizz_deploy.pub
```

Скопируйте публичный ключ и добавьте его в GitHub: репозиторий -> **Settings -> Deploy keys -> Add deploy key** (только чтение, без записи).

Настройте SSH на этот ключ:

```bash
cat >> ~/.ssh/config <<'CFG'
Host github.com
  IdentityFile ~/.ssh/crm_bizz_deploy
  IdentitiesOnly yes
CFG
chmod 600 ~/.ssh/config
ssh -T git@github.com   # должно ответить "successfully authenticated"
```

Клонирование:

```bash
mkdir -p /opt && cd /opt
git clone git@github.com:<ВАШ_ЛОГИН>/CRM_BIZZ.git crm-bizz
cd crm-bizz
```

Дальнейшие обновления — `git pull` (делает `deploy.sh`).

### Вариант B — rsync с вашего компьютера (WSL)

Если репозиторий приватный и deploy key не нужен. Команда выполняется в WSL, в корне проекта:

```bash
rsync -avz --delete \
  --exclude node_modules --exclude .venv --exclude backend/.venv \
  --exclude dist --exclude backups --exclude '.env*' \
  -e "ssh -i ~/.ssh/id_ed25519" \
  ./ root@83.141.68.53:/opt/crm-bizz/
```

`.env*` исключён намеренно: `.env.prod` с секретами создаётся на сервере (шаг 3), а не копируется с ноутбука. Скрипт `deploy.sh` при варианте B работает без `git pull`: вызывайте его как `./deploy.sh` с опцией пропуска git (см. примечание в конце).

---

## 3. Настройка `.env.prod`

```bash
cd /opt/crm-bizz
cp .env.prod.example .env.prod
chmod 600 .env.prod
nano .env.prod
```

Заполните все значения `CHANGE_ME`:

| Переменная | Что вписать |
|---|---|
| `POSTGRES_PASSWORD`, `DATABASE_URL` | один и тот же сильный пароль (`openssl rand -base64 32`). В `DATABASE_URL` хост остаётся `db`. |
| `SECRET_KEY` | `python3 -c "import secrets; print(secrets.token_urlsafe(48))"` |
| `TELEGRAM_BOT_TOKEN` | токен от @BotFather |
| `TELEGRAM_BOT_USERNAME` | имя бота без `@` |
| `TELEGRAM_ADMIN_ID` | ваш Telegram ID (число) |

`deploy.sh` откажется запускаться, пока в `.env.prod` есть `CHANGE_ME`.

---

## 4. DNS и замена плейсхолдера домена

Когда домен подтвердят, создайте **A-запись** у регистратора:

```
crmbizz.ru      A   83.141.68.53
www.crmbizz.ru A   83.141.68.53
```

Когда домен заработает, замените плейсхолдер во всех файлах одной командой (из корня проекта):

```bash
# замените crmbizz.ru на ваш настоящий домен, например example.ru
grep -rl 'crmbizz\.ru' --exclude-dir=node_modules --exclude-dir=.git . | xargs sed -i 's/crmbizz\.ru/ваш-домен.ru/g'
```

После замены обновите `CORS_ORIGINS`, `MINI_APP_URL` в `.env.prod` и перезапустите стек (`./deploy.sh`).

---

## 5. SSL-сертификат (certbot)

Выполняется **после** того, как DNS указывает на сервер (иначе Let's Encrypt не выдаст сертификат).

```bash
# Конфиг nginx из репозитория
sudo cp /opt/crm-bizz/nginx/prod.conf /etc/nginx/sites-available/crm-bizz
sudo ln -sf /etc/nginx/sites-available/crm-bizz /etc/nginx/sites-enabled/crm-bizz
sudo nginx -t && sudo systemctl reload nginx

# Сертификат и автоматический HTTPS-редирект
sudo certbot --nginx -d crmbizz.ru -d www.crmbizz.ru
```

Certbot сам добавит блок `443` и редирект с `80`. Проверка автообновления: `sudo certbot renew --dry-run`.

---

## 6. Запуск

```bash
cd /opt/crm-bizz
./deploy.sh
```

Скрипт: обновляет код, собирает Mini App, кладёт его в `/var/www/crm-mini-app`, пересобирает и поднимает контейнеры, применяет миграции (`alembic upgrade head`), проверяет `/health`.

---

## 7. Webhook бота

Бот в `docker-compose.prod.yml` работает в режиме long polling (`python -m bot.main`), webhook не обязателен. Если переходите на webhook, зарегистрируйте его (замените `<TOKEN>`):

```bash
curl -X POST "https://api.telegram.org/bot<TOKEN>/setWebhook?url=https://crmbizz.ru/webhook"
```

Проверка: `curl "https://api.telegram.org/bot<TOKEN>/getWebhookInfo"`.

---

## 8. Mini App в @BotFather

1. Откройте @BotFather -> `/mybots` -> ваш бот.
2. **Bot Settings -> Menu Button** (или **Configure Mini App**) -> укажите HTTPS-URL: `https://crmbizz.ru`.
3. Для нового приложения: **New Mini App** -> HTTPS URL `https://crmbizz.ru`.

URL должен быть `https://` — Telegram не открывает `http`.

---

## 9. Проверка

```bash
# API через nginx (HTTPS)
curl -fsS https://crmbizz.ru/api/v1/health

# Внутри сервера: контейнеры здоровы
docker compose -f docker-compose.prod.yml --env-file .env.prod ps

# Заголовки безопасности
curl -I https://crmbizz.ru | grep -iE 'x-frame|x-content-type|referrer-policy|content-security'
```

Затем откройте бота в Telegram и нажмите кнопку Mini App: интерфейс должен загрузиться.

---

## 10. Бэкапы по расписанию (cron)

Скрипт `scripts/backup_db.sh` выполняет `pg_dump` внутри контейнера `db`, поэтому версия клиента всегда совпадает с сервером. Он читает `backend/.env`, но в проде **нужно указывать `.env.prod`**: сделайте так, чтобы скрипт брал переменные из него через окружение, либо задайте `POSTGRES_*` в cron.

```bash
crontab -e
```

Добавьте строку (бэкап каждый день в 03:00, хранение 7 дней):

```
0 3 * * * cd /opt/crm-bizz && BACKUP_DIR=/opt/crm-bizz/backups /opt/crm-bizz/scripts/backup_db.sh >> /var/log/crm-backup.log 2>&1
```

> Важно: в `docker-compose.prod.yml` сервис `db` называется так же, но скрипт использует `docker-compose.yml` из `backend/` (он же dev). Перед включением cron убедитесь, что `scripts/backup_db.sh` указывает на `docker-compose.prod.yml` (см. примечание в конце).

---
## 10a. Проверка восстановления

Бэкап без проверенного восстановления не считается бэкапом. Проверяйте восстановление на **отдельной тестовой базе**, а не на рабочей: `restore_db.sh` стирает таблицы целевой базы.

```bash
cd /opt/crm-bizz

# 1. Снять свежий бэкап (БД из .env.prod).
COMPOSE_FILE=docker-compose.prod.yml ENV_FILE=.env.prod ./scripts/backup_db.sh

# 2. Найти файл и убедиться, что он непустой.
ls -la backups/ | tail -3

# 3. Создать тестовую базу (на том же сервере PostgreSQL).
docker compose -f docker-compose.prod.yml --env-file .env.prod exec -T db \
  psql -U "$POSTGRES_USER" -d postgres -c 'CREATE DATABASE crm_restore_test;'

# 4. Восстановить в тестовую базу. Скрипт попросит ввести имя базы для подтверждения.
POSTGRES_DB=crm_restore_test COMPOSE_FILE=docker-compose.prod.yml ENV_FILE=.env.prod \
  ./scripts/restore_db.sh backups/crm_backup_YYYY-MM-DD_HH-MM.dump

# 5. Сверить счётчики: в тестовой базе должны совпасть с рабочей.
for db in "$POSTGRES_DB" crm_restore_test; do
  docker compose -f docker-compose.prod.yml --env-file .env.prod exec -T db \
    psql -U "$POSTGRES_USER" -d "$db" -t -A -c \
    "SELECT 'businesses', count(*) FROM businesses UNION ALL SELECT 'clients', count(*) FROM clients UNION ALL SELECT 'invoices', count(*) FROM invoices;"
done

# 6. Удалить тестовую базу.
docker compose -f docker-compose.prod.yml --env-file .env.prod exec -T db \
  psql -U "$POSTGRES_USER" -d postgres -c 'DROP DATABASE crm_restore_test;'
```

Что считается успехом: `restore_db.sh` завершился с `Restore finished.`, а счётчики `businesses`, `clients`, `invoices` в обеих базах совпадают.

> **Ограничение проверки.** Сверка проводилась на dev-данных, где в `invoices` 0 записей, поэтому восстановление счетов **не подтверждено**. Перед деплоем повторите шаги 1–6 на базе, где есть оплаченные счета, и убедитесь, что `invoices` и `invoices.commission_amount` восстанавливаются.

Если `restore_db.sh` выводит `not a custom-format pg_dump file`, файл повреждён или это не дамп `backup_db.sh`. Восстанавливать такой файл нельзя: база не тронута, и это правильно.

## 11. Откат

```bash
cd /opt/crm-bizz
git log --oneline -5            # найдите предыдущий рабочий коммит
./deploy.sh <коммит>            # переключит код, пересоберёт и перезапустит
```

Миграции назад `deploy.sh` не откатывает. Если новая миграция несовместима с откатом, сначала восстановите БД из бэкапа (`scripts/restore_db.sh`).

---

## Примечания и известные ограничения

- **Путь `WEB_ROOT`** по умолчанию `/var/www/crm-mini-app`. nginx из `nginx/prod.conf` отдаёт статику именно оттуда.
- **Вариант B (rsync)** не содержит `.git`, поэтому `git pull` в `deploy.sh` упадёт. В этом случае запускайте деплой так: `SKIP_GIT=1`, см. задачу для скрипта.
- **API на 127.0.0.1:8000** опубликован только на loopback. Снаружи доступен только через nginx.
- **PostgreSQL и Redis** не публикуются наружу вообще.

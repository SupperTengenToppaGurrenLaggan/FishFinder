# FishFinder

FishFinder — учебный проект для поиска актуальной информации о рыбалке. Проект состоит из Android-приложения, REST API, Telegram-worker и PostgreSQL. Backend получает публикации из Telegram-каналов, разбирает текст, сохраняет структурированные данные и отдаёт их мобильному приложению.

## Что умеет проект

### Android-приложение

- показывает свежие рыболовные публикации;
- ищет информацию по региону и виду рыбы;
- отображает место, наживку, активность клёва и рекомендации;
- открывает найденную точку на карте OpenStreetMap;
- показывает рекомендации по снастям;
- хранит локальный профиль пользователя;
- отправляет настройки профиля и push-уведомлений в backend;
- получает варианты регионов и рыб из PostgreSQL через API.

### Backend

- принимает новые публикации через Telegram-бота;
- извлекает регион, вид рыбы, место, наживку и другие данные;
- нормализует локации и определяет координаты;
- хранит пользователей, публикации, настройки и справочники в PostgreSQL;
- предоставляет REST API на FastAPI;
- отправляет push-уведомления через Firebase Admin SDK;
- при наличии настроек синхронизирует пользователей с Google Sheets;
- разделяет публикации на актуальные, архивные и устаревшие;
- применяет версионированные SQL-миграции перед запуском API и Telegram-worker.

## Архитектура

При запуске через Docker Compose поднимаются четыре сервиса:

```text
Android-приложение
        │ HTTP
        ▼
FastAPI API ───────────────► PostgreSQL
        ▲                       ▲
        │                       │
Telegram-worker ────────────────┘

Перед API и worker запускается одноразовый сервис migrate,
который применяет SQL-миграции к PostgreSQL.
```

| Сервис | Назначение |
|---|---|
| `db` | PostgreSQL 16 и постоянный Docker volume с данными |
| `migrate` | применяет новые SQL-файлы из `fishing-bot/migrations/` и завершается |
| `api` | FastAPI-сервер на порту `8080` |
| `bot` | Telegram-worker, который получает и обрабатывает публикации |

## Структура проекта

```text
FishFinder/
├── fishing-bot/
│   ├── api_service.py                 # FastAPI и REST endpoint-ы
│   ├── bot_service.py                 # Telegram-worker
│   ├── db.py                          # PostgreSQL, запросы, seed-данные
│   ├── migrate.py                     # CLI для SQL-миграций
│   ├── migrations/
│   │   └── V001__initial_schema.sql   # начальная схема БД
│   ├── post_parser.py                 # разбор текста публикации
│   ├── location_parser.py             # нормализация названий мест
│   ├── map_geocoder.py                # получение координат
│   ├── sheets_handler.py              # Google Sheets
│   ├── .env.example                   # пример переменных окружения
│   ├── Dockerfile
│   └── docker-compose.yml
├── myApp/
│   ├── app/src/main/java/...          # Android-код на Java
│   ├── app/src/main/res/              # layout, drawable и XML-конфигурация
│   ├── app/build.gradle.kts           # адрес API и API-ключ клиента
│   └── settings.gradle.kts
|                 
|                             
└── README.md
```

## Технологии

### Backend

- Python 3.12;
- FastAPI и Uvicorn;
- PostgreSQL 16 и `asyncpg`;
- `python-telegram-bot`;
- Firebase Admin SDK;
- Google Sheets API через `gspread`;
- `httpx`;
- Docker и Docker Compose.
- Java 11.

### Android

- Java 11;
- Android SDK: `minSdk 26`, `targetSdk 36`, `compileSdk 36`;
- Retrofit, Gson и OkHttp;
- Firebase Cloud Messaging;
- osmdroid и OpenStreetMap;
- Gradle Kotlin DSL.

## Быстрый запуск через Docker

### Требования

- Docker Desktop или Docker Engine с Compose;
- свободные порты `8080` и `5433`;
- Telegram-токен для запуска полного набора сервисов, включая `bot`;
- Firebase и Google Sheets необязательны.

### 1. Создайте `.env`

```bash
cd fishing-bot
cp .env.example .env
```

На Windows файл можно скопировать вручную.

Минимально проверьте следующие значения:

```env
POSTGRES_DB=fishing_bot
POSTGRES_USER=postgres
POSTGRES_PASSWORD=change_me
API_KEY=change_me_too
BOT_TOKEN=
```

`API_KEY` должен совпадать со значением `BuildConfig.API_KEY` в Android-приложении. Если `API_KEY` оставить пустым, проверка заголовка `X-API-Key` на защищённых endpoint-ах будет отключена.

### 2. Добавьте ключи

Для Firebase Admin:

```text
fishing-bot/firebase-admin-key.json
```

и в `.env`:

```env
FIREBASE_CREDENTIALS=firebase-admin-key.json
```

Для Google Sheets:

```text
fishing-bot/google-sheets-file.json
```

и в `.env`:

```env
SPREADSHEET_ID=идентификатор_таблицы
```

Реальные JSON-ключи и `.env` исключены через `.gitignore`. В репозитории должны оставаться только файлы `*.example.json` без настоящих секретов.

> В текущем `docker-compose.yml` JSON-файлы подключаются в контейнеры как bind mounts. Если интеграции не используются, можно оставить `FIREBASE_CREDENTIALS` и `SPREADSHEET_ID` пустыми. При использовании интеграций реальные файлы должны существовать до запуска контейнеров.

### 3. Запустите проект

```bash
docker compose up -d --build
```

Порядок запуска:

1. PostgreSQL проходит healthcheck;
2. `migrate` применяет ожидающие SQL-миграции;
3. после успешных миграций запускаются `api` и `bot`.

Проверка:

- API: `http://localhost:8080`;
- Swagger UI: `http://localhost:8080/docs`;
- healthcheck: `http://localhost:8080/health`;
- PostgreSQL с компьютера: `127.0.0.1:5433`.

Логи всех сервисов:

```bash
docker compose logs -f
```

Логи отдельного сервиса:

```bash
docker compose logs -f api
```

### 4. Остановка

Остановить контейнеры, сохранив базу:

```bash
docker compose down
```

Повторный запуск использует тот же named volume:

```bash
docker compose up -d
```

Удалить контейнеры вместе с Docker volume и всей базой:

```bash
docker compose down -v
```

Команда с `-v` необратимо удаляет данные PostgreSQL из Docker volume.

## Миграции PostgreSQL

Схема БД хранится в SQL-файлах каталога:

```text
fishing-bot/migrations/
```

Применённые версии записываются в таблицу `schema_migrations`. При обычном `docker compose up` миграции запускаются автоматически отдельным сервисом `migrate`.

### Проверить статус

```bash
docker compose run --rm migrate python migrate.py status
```

### Создать файл новой миграции

```bash
docker compose run --rm migrate python migrate.py create "add_new_column"
```

Команда только создаёт следующий файл, например:

```text
migrations/V002__add_new_column.sql
```

После этого SQL-изменения нужно вписать в созданный файл вручную.

### Применить миграции вручную

```bash
docker compose run --rm migrate python migrate.py apply
```

Правила работы:

- применённый SQL-файл не редактируют — для следующего изменения создают новую версию;
- файлы миграций обязательно добавляют в Git;
- `V001` поддерживает baseline: если вся старая схема уже существует, миграция отмечается применённой без повторного создания таблиц;
- если обнаружена только часть ожидаемых таблиц, мигратор останавливается, чтобы не повредить данные;
- `db.py` больше не создаёт структуру таблиц: он проверяет наличие схемы и загружает начальные справочники.


## Локальный запуск backend без Docker

### 1. Подготовьте Python

```bash
cd fishing-bot
python -m venv .venv
```

Linux/macOS:

```bash
source .venv/bin/activate
```

Windows PowerShell:

```powershell
.venv\Scripts\Activate.ps1
```

Установите зависимости:

```bash
pip install -r requirements.txt
```

### 2. Подготовьте PostgreSQL

Создайте пустую БД и укажите локальные параметры в `.env`, например:

```env
PGHOST=127.0.0.1
PGPORT=5432
PGDATABASE=fishing_bot
PGUSER=postgres
PGPASSWORD=your_password
DATABASE_URL=postgresql://postgres:your_password@127.0.0.1:5432/fishing_bot
```

Порт `5433` используется только для подключения с компьютера к PostgreSQL из текущего Docker Compose. У обычной локальной установки PostgreSQL чаще используется `5432`.

### 3. Примените миграции

```bash
python migrate.py apply
```

Проверить состояние:

```bash
python migrate.py status
```

### 4. Запустите API

```bash
python api_service.py
```

### 5. Запустите Telegram-worker

В другом терминале с активированным виртуальным окружением:

```bash
python bot_service.py
```

Для worker нужен корректный `BOT_TOKEN`. API может работать без Telegram, Firebase и Google Sheets, но соответствующие функции будут отключены.

## Основные переменные окружения

| Переменная | Назначение | Значение по умолчанию |
|---|---|---|
| `DATABASE_URL` | полный DSN PostgreSQL | не задан |
| `POSTGRES_DSN` | альтернативное имя DSN | не задан |
| `PGHOST` | адрес PostgreSQL для Python | `127.0.0.1` |
| `PGPORT` | порт PostgreSQL для Python | `5432` |
| `PGDATABASE` | имя БД | `fishing_bot` |
| `PGUSER` | пользователь БД | `postgres` |
| `PGPASSWORD` | пароль БД | `postgres` |
| `POSTGRES_DB` | имя БД для контейнера PostgreSQL | `fishing_bot` |
| `POSTGRES_USER` | пользователь контейнера PostgreSQL | `postgres` |
| `POSTGRES_PASSWORD` | пароль контейнера PostgreSQL | `postgres` |
| `HTTP_HOST` | адрес FastAPI | `0.0.0.0` |
| `HTTP_PORT` | порт FastAPI | `8080` |
| `SERVICE_VERSION` | версия, показываемая API | `1.1.0` |
| `API_KEY` | ключ для защищённых endpoint-ов | пусто, защита отключена |
| `BOT_TOKEN` | токен Telegram-бота | не задан |
| `FIREBASE_CREDENTIALS` | путь к JSON Firebase Admin | пусто |
| `SPREADSHEET_ID` | ID Google Sheets | пусто |
| `ACTIVE_POST_DAYS` | период актуальных публикаций | `7` |
| `ARCHIVE_POST_DAYS` | граница архивных публикаций | `30` |
| `DELETE_POSTS_AFTER_DAYS` | возраст публикаций для удаления | `90` |
| `ENABLE_EXPIRED_POST_DELETE` | разрешить удаление старых публикаций | `1` |
| `SEARCH_SCAN_LIMIT` | максимум строк, просматриваемых поиском | `2000` |
| `POSTGRES_POOL_MIN` | минимальный размер пула | `1` |
| `POSTGRES_POOL_MAX` | максимальный размер пула | `10` |
| `POSTGRES_COMMAND_TIMEOUT` | таймаут команды PostgreSQL, секунд | `30` |

`CLEAR_DB_ON_START` и `ENABLE_DB_CLEANUP` являются служебными переключателями. Не включайте их без понимания последствий.

## REST API

| Метод | Маршрут | Назначение | API-ключ |
|---|---|---|---|
| `GET` | `/health` | состояние API, БД и интеграций | нет |
| `GET` | `/cities` | базовый список городов и регионов | нет |
| `GET` | `/search_options` | регионы и виды рыб из БД | нет |
| `GET` | `/actual_posts` | свежие публикации | нет |
| `GET` | `/gear_recommendations` | рекомендации по снастям | нет |
| `POST` | `/search_posts` | поиск публикаций по ключевым словам | нет |
| `POST` | `/get_fishing_info` | подбор рыболовной информации | нет |
| `POST` | `/register_user` | регистрация пользователя | `X-API-Key` |
| `POST` | `/update_profile` | обновление профиля | `X-API-Key` |
| `POST` | `/update_push_settings` | настройки push-уведомлений | `X-API-Key` |
| `POST` | `/test_push` | тестовая отправка push | `X-API-Key` |

На поисковые и изменяющие endpoint-ы действует in-memory rate limiting. После перезапуска API его счётчики сбрасываются; при нескольких экземплярах API счётчики не синхронизируются.

## Настройка Android-приложения

### Требования

- Android Studio;
- Android SDK 36;
- устройство с Android API 26+ или эмулятор;
- доступный backend.

### Firebase Android

Поместите клиентскую конфигурацию Firebase в:

```text
myApp/app/google-services.json
```

Это другой файл, не `firebase-admin-key.json` backend-а.

### Адрес API и API-ключ

Они сейчас задаются в:

```text
myApp/app/build.gradle.kts
```

В блоках `debug` и `release` находятся значения:

```kotlin
buildConfigField("String", "API_BASE_URL", "\"http://10.0.2.2:8080/\"")
buildConfigField("String", "API_KEY", "\"тот_же_ключ_что_в_backend\"")
```

Завершающий `/` в URL обязателен для Retrofit.

Для Android Emulator:

```text
http://10.0.2.2:8080/
```

Для физического телефона используйте локальный IP компьютера, например:

```text
http://192.168.1.100:8080/
```

Телефон и компьютер должны находиться в одной сети. Тот же IP необходимо разрешить в:

```text
myApp/app/src/main/res/xml/network_security_config.xml
```

После изменения `build.gradle.kts` выполните Gradle Sync и пересоберите приложение.

### Сборка APK

```bash
cd myApp
```

Linux/macOS:

```bash
./gradlew :app:assembleDebug
```

Windows:

```bat
gradlew.bat :app:assembleDebug
```

Результат:

```text
myApp/app/build/outputs/apk/debug/
```

## Данные и резервные копии

Данные Docker PostgreSQL хранятся не в папке проекта, а в named volume:

```text
fishing_bot_postgres_data
```

Файл `backup_before_migrations.dump` не нужен для запуска приложения и не используется мигратором. Это отдельная резервная копия старого состояния БД.

Его можно удалить из проекта, если:

- миграции уже успешно проверены;
- нужные данные присутствуют в текущей БД;
- откат к состоянию до миграций больше не требуется.

Если хочется сохранить страховочную копию, перенесите dump за пределы репозитория, например в приватную папку резервных копий. Дампы могут содержать публикации, пользователей, телефоны, FCM-токены и другие данные, поэтому их нельзя публиковать в Git.

Для создания нового custom-format dump:

```bash
pg_dump -Fc -h 127.0.0.1 -p 5433 -U postgres -d fishing_bot -f fishing_bot.dump
```

Для восстановления обычно используется `pg_restore`. Восстановление лучше выполнять в отдельную пустую БД, а не поверх рабочей.

## Что не должно попадать в Git

```text
fishing-bot/.env
fishing-bot/firebase-admin-key.json
fishing-bot/google-sheets-file.json
myApp/app/google-services.json
myApp/local.properties
*.dump
*.backup
*.sql.gz
__pycache__/
.gradle/
.idea/
**/build/
```

Если файл был добавлен в Git раньше, одного `.gitignore` недостаточно. Его нужно убрать из индекса, не удаляя локальную копию:

```bash
git rm --cached путь/к/файлу
```

После случайной публикации настоящего токена или приватного ключа его нужно отозвать и выпустить заново, даже если файл затем удалён из репозитория.

## Частые проблемы

### `migrate` завершился с ошибкой

```bash
docker compose logs migrate
```

Проверьте параметры PostgreSQL и список миграций. При сообщении `Partial schema detected` не создавайте недостающие таблицы наугад: сначала сравните старую БД с `V001__initial_schema.sql` и сделайте резервную копию.

### API не стартует после миграции

```bash
docker compose ps
docker compose logs api
docker compose logs db
```

Убедитесь, что `migrate` завершился с кодом `0` и PostgreSQL прошёл healthcheck.

### Android не подключается

Проверьте:

- правильный `API_BASE_URL` и `/` в конце;
- доступность `http://IP_КОМПЬЮТЕРА:8080/health` из локальной сети;
- разрешённый IP в `network_security_config.xml`;
- firewall;
- совпадение `API_KEY` в Android и `.env`.

### На эмуляторе не работает `localhost`

Используйте `10.0.2.2`, потому что `localhost` внутри эмулятора указывает на сам эмулятор.

### Telegram-worker перезапускается

Проверьте `BOT_TOKEN`, доступ к Telegram и логи:

```bash
docker compose logs -f bot
```

### Firebase или Google Sheets недоступны

Основной API продолжает работать без этих интеграций. Проверьте наличие JSON-файлов, значения `.env` и права сервисного аккаунта.


## Статус проекта

FishFinder находится в разработке и используется как учебный/дипломный проект. Рекомендации формируются на основе пользовательских публикаций и не гарантируют результат рыбалки.

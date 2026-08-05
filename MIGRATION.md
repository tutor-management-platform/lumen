# Перенос Lumen с Java на Python

Рабочая записка для продолжения в новой сессии. Читается за пару минут и заменяет весь предыдущий диалог.

## Что происходит

Бэкенд Lumen (платформа управления репетиторством, дипломный проект) переписывается с Java 25 / Spring Boot 4 / jOOQ на Python 3.13 / FastAPI / SQLAlchemy 2.0 async.

- **Старый репозиторий:** `/Users/alieksieiev/Desktop/lumen` (Java, только для чтения — источник правды по поведению)
- **Новый репозиторий:** `/Users/alieksieiev/PycharmProjects/lumen` (здесь вся работа), remote `tutor-management-platform/lumen`
- **Защита диплома:** примерно март 2027
- **Эталон структуры:** https://github.com/microblogging-platform/user-management-service — публичный, клонируется, при вопросах «как оформить» смотреть туда

Причина переезда: работа ищется только на Python, защищать диплом на нём проще. Фронтенд трогать нельзя — HTTP-контракт должен остаться прежним.

## Правила работы

Заданы пользователем, соблюдать без напоминаний:

- Общение **на русском**
- Коммиты **маленькие и частые**, не одной кучей; conventional commits; **никаких упоминаний Claude/AI и Co-Authored-By**
- Всё пока в `main`, отдельных веток нет, пока не догоним джаву
- **Не пушить.** Только локальные коммиты, пуш — по отдельной команде
- На каждую задачу — тикет в GitHub, подзадачей эпика #1; закрывать по мере попадания кода в репозиторий
- **Код без докстрингов и комментариев.** Остаются только директивы: `# noqa`, `# pragma: no cover`, `# type: ignore`. «Почему» уходит в текст коммита. После удаления докстринга прогонять `ruff format`, иначе остаётся пустая строка после `class`
- Каждый этап начинать по подтверждению пользователя, не забегать вперёд

## Состояние на сейчас

Закрыто: тикеты #2–#7, #9–#21. Открыто: **#8** (import-linter, отложен до появления второго модуля) и эпик **#1**. Этап 2 — identity — закрыт целиком, кроме OAuth.

Последние коммиты:

```
293d7cd test: mirror the source tree
75d6a6e test(identity): cover the auth and user endpoints
8114cc5 feat(identity): add the auth and user routers
208a75b feat(identity): add the api dependencies and schemas
bdf83d4 feat(identity): add the auth cookie manager
5b14d81 refactor(core): share the UTC timestamp serialiser
232bd27 feat(identity): add the profile use cases
466c2b7 feat(core): map a rejected input to 400
49931d4 feat(identity): add the refresh token use case
```

303 теста зелёные, `ruff check`, `ruff format --check`, `mypy src`, `alembic check` — чисто. Ничего не запушено.

## Проверка (гонять после каждого изменения)

```bash
cd /Users/alieksieiev/PycharmProjects/lumen
uv run ruff format src tests
uv run ruff check src tests
uv run mypy src
uv run alembic check              # модели против миграций
uv run pytest -m "not integration" -q   # быстрый прогон, без Docker
uv run pytest -q                  # всё; интеграционные поднимают Postgres 17 в Testcontainers
```

База для ручной работы: `docker compose up -d`, слушает **localhost:5433**.

## Структура

Модульный монолит: `src/lumen/<module>/`. Внутри модуля — раскладка эталона:

```
identity/
  domain/
    entities/          pydantic-модели поверх TimestampMixin, с бизнес-методами
    enums/             Role
    interfaces/
      repositories/    UserRepository, TutorProfileRepository, OAuthConnectionRepository (Protocol)
      security/        PasswordHasher, TokenService, TokenEncryptor, AccessClaims, RefreshClaims
    exceptions.py      InvalidCredentialsError, UserDeactivatedError, TokenRevokedError,
                       IncorrectPasswordError, PasswordlessAccountError
  application/
    dto/               auth.py (команды + TokenPair), user.py (команды + UserSummary)
    services/          IdentityQueryService — публичное чтение для других модулей
    usecases/
      base.py          UseCase (ABC)
      auth/            register_user, login_user, refresh_token — файл на действие
      users/           get_current_user, update_user, change_password,
                       deactivate_user, reactivate_user, purge_deactivated_users
  infrastructure/
    db/models/         UserModel, TutorProfileModel
    db/mappers/        BaseMapper[DomainT, ModelT], синглтоны user_mapper, tutor_profile_mapper
    db/repositories/   SqlAlchemyUserRepository, SqlAlchemyTutorProfileRepository
    security/          PyJWTService, Argon2PasswordHasher, AuthCookieManager
  presentation/api/    dependencies.py (провайдеры + CurrentUserId), router.py,
                       endpoints/{auth,user}.py, schemas/{auth,user}.py
```

Общее: `src/lumen/core/` (config, db, errors, schemas) и `src/lumen/shared/domain/` (ids, value_objects, mixins).

Тесты повторяют дерево исходников один в один, как `src/test` в джаве: `tests/identity/application/usecases/auth/test_login_user.py` тестирует `src/lumen/identity/application/usecases/auth/login_user.py`. Файл на модуль. Каталогов `unit/` и `integration/` нет — деление живёт маркером, который `pytest_collection_modifyitems` в `tests/conftest.py` вешает сам на всё, что просит фикстуру контейнера. Быстрый прогон — `pytest -m "not integration"` (2.9 с, Docker не нужен).

Фикстуры лежат в conftest самого глубокого каталога, которому они нужны: `tests/identity/conftest.py` — `user`/`make_user`, `tests/identity/application/conftest.py` — моки репозиториев и сервисов, ниже они переопределяются под нужды ветки. `--import-mode=importlib` обязателен: два `test_user.py` на разных путях в режиме prepend конфликтуют.

## Принятые решения и почему

Это то, что нельзя вывести из кода — при сомнении не переигрывать молча.

**Идентификаторы — `NewType` над `UUID`**, не классы-обёртки. mypy ловит подмену типа, в рантайме это обычный UUID, поэтому уходит прямо в SQLAlchemy и pydantic без разворачивания. `TutorId`/`StudentId` построены над `UserId`: тьютор — это юзер, поэтому передать `TutorId` туда, где ждут `UserId`, можно, наоборот — нет. ID-типы обязаны быть в `type_annotation_map` в `core/db/base.py`, иначе SQLAlchemy ругается депрекейшеном.

**Value objects — аннотированные типы, а не датаклассы.** Датакласс не умеет валидироваться из строки, которую отдаёт колонка БД, а сущности теперь pydantic. `Email` = `EmailStr` + strip + lower (без `str.lower` два написания адреса дадут два аккаунта). `PhoneNumber` = `pydantic-extra-types` с `number_format="E164"` — по умолчанию он пишет `tel:+48-22-...`, а джава писала E.164. `Timezone` удалён: pydantic валидирует `ZoneInfo` сам. `Money` остался моделью (сумма + валюта). Таблица ISO 4217 своя: в stdlib аналога `java.util.Currency` нет, а `pycountry` тяжёлый и не знает ANG/SLL/ZWL.

**Интерфейсы — `typing.Protocol` + `@abstractmethod`, реализации наследуют явно, префикса `I` нет.** Префикс `I` — конвенция C#/Java, PEP 8 её не знает. `@abstractmethod` обязателен: в `Protocol` тело `...` само по себе абстрактным метод не делает, и без декоратора забытый метод молча наследуется и возвращает `None` вместо ошибки. С ним поведение как у ABC — `TypeError` при создании объекта, — плюс структурная проверка остаётся доступной для моков. Проверено на опечатке в имени метода: ловится и в рантайме, и mypy.

**Сущности — pydantic с бизнес-методами.** Эталон держит сущности голыми, а логику в use case; пользователь выбрал гибрид, чтобы нельзя было забыть бампнуть `token_version` или деактивировать дважды. Джавовская пара «приватный конструктор + `reconstitute`» не нужна: конструктор датакласса/модели и есть реконструкция, id приходит из `default_factory`.

**Имена таблиц и колонок — ровно как в джаве**, включая зарезервированное `"user"`, чтобы питон мог смотреть в ту же базу. Имена констрейнтов — по питоновской конвенции из `NAMING_CONVENTION`, на запросы они не влияют.

**Одна миграция `6f87db5058ca`** вместо десяти Flyway-файлов — сразу итоговая схема. `oauth_connection` намеренно отложен до этапа OAuth, чтобы `alembic check` не видел расхождения с метаданными.

### Расхождения с джавой — осознанные

| Что | Как в джаве | Как сейчас | Почему |
|---|---|---|---|
| `IllegalStateException` | 409 в коде, 400 в CLAUDE.md | 409 | Пошёл за кодом. В джавовском `CLAUDE.md` ошибка |
| 401 | пустое тело | единый `ErrorResponse` | Не было исключения, дающего 401 — добавлен `AuthenticationError` |
| Хеш пароля | bcrypt (`BCryptPasswordEncoder`) | argon2id, m=19456 t=2 p=1 (OWASP) | Продовых юзеров из джавы не оказалось, так что переносить хеши не пришлось. argon2 memory-hard, bcrypt — нет |
| Пароль >72 байт | Spring молча обрезал | читается целиком | Лимит был бековый, у argon2 его нет. Обрезка склеивала пароли с общими первыми 72 байтами |
| JWT-секрет | любой длины | минимум 32 символа, иначе старт падает | Короче — слабее рекомендации RFC 7518 для HS256 |
| Логин в OAuth-аккаунт | «This account uses social login» | «Invalid email or password» | Отдельное сообщение выдаёт, что адрес зарегистрирован и сидит на Google |
| Логин с несуществующим адресом | хеширование не вызывается | `spend_verify_time` вхолостую | Иначе разница ~100 мс позволяет перебором собрать список почт |
| `a@b.c` | отвергался | принимается | `email-validator` считает синтаксически валидным; односимвольных TLD не бывает |
| Провал логина и refresh | 400 (`IllegalArgumentException`) | 401 (`AuthenticationError`) | 400 значит «запрос кривой», а он корректен — не подошли данные. Фронтовый перехватчик разлогинивает по 401 |
| Refresh с токеном удалённого юзера | 404 | 401, «Token has been revoked» | Токен мёртв в любом случае, а 404 подтверждал бы, у каких id ещё есть аккаунт |
| Неверный текущий пароль на change-password | 400 | 400 (`InvalidInputError`) | Тот же код, но своё исключение: 401 здесь разлогинил бы того, кто уже вошёл |

Контракт, который **менять нельзя**: camelCase в JSON, пути `/api/...` (не `/api/v1`, хоть в эталоне и так), куки `access_token` (path `/`, 900 c) и `refresh_token` (path `/api/auth`, 604800 c), HttpOnly + SameSite=Lax, claims JWT (`sub`/`email`/`role`/`type=access`; `sub`/`type=refresh`/`ver`), формат `ErrorResponse` с `Z` на конце таймстампа.

## Эндпоинты, которые уже отвечают

`POST /api/auth/{register,login,refresh,change-password,logout}`, `GET|PUT|DELETE /api/users/me`, `POST /api/users/me/reactivate`. Статусы и тела сверены с `AuthController.java` / `UserController.java` и закрыты интеграционными тестами в `tests/integration/api/`.

Аутентификация — зависимость `CurrentUserId`: сначала заголовок `Authorization: Bearer`, потом кука `access_token`, дальше только claims. В базу она **не ходит намеренно** — деактивированный юзер обязан достучаться до `/reactivate`, а проверка живости его бы заперла.

## Что дальше

**Этап 3 — OAuth.** Authlib, Google OIDC, шифрование токенов Fernet, таблица `oauth_connection` со своей миграцией. Источники: `CustomOidcUserService`, `OAuth2LoginSuccessHandler`, `OAuthAttributeMapper`, `TokenEncryptor`, `CookieOAuth2AuthorizationRequestRepository`. Тикетов пока нет — завести перед началом.

Дальше: **4** — workspace; **5** — student и контракты import-linter (тикет #8); **6** — планировщик (`PurgeDeactivatedUsersUseCase` ждёт APScheduler, в джаве крон `0 0 3 * * *`), Scalar на `/docs`, README, удаление джава-дерева.

## Грабли

- **Имена каталогов обоих репозиториев — `lumen`**, поэтому docker compose давал им один проект и питон-стек ходил в базу джавы. Вылечено `name: lumen-py`, контейнеры `lumen-py-*`, порт 5433. Не откатывать.
- `src/lumen/py.typed` **обязателен**. Без него пакет не экспортирует типы, и mypy на любом внешнем файле выдаёт `missing library stubs or py.typed marker` — типобезопасность ID молча перестаёт работать за пределами `src`.
- В `setup-uv` плавающих мажорных тегов выше **v7** нет, v8/v9 существуют только как точные версии. В CI закреплено `astral-sh/setup-uv@v9.0.0`.
- `alembic check` — единственная защита от расхождения моделей и миграций. Гонять после каждой правки моделей.
- Интеграционные тесты иногда падают пачкой на старте контейнера. Прежде чем чинить — перезапустить и посмотреть настоящую ошибку через `--tb=short`, список `ERROR` в конце вывода её не показывает.
- `session.execute(delete(...))` в стабах возвращает `Result` без `rowcount`. Считать через `.returning(...)`, а не кастом.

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

Закрыто: тикеты #2–#7, #9–#21, #26–#35. Открыто: **#8** (import-linter — теперь модулей три, откладывать больше нечего), **#22–#25** (OAuth: код в репозитории, тикеты закрыть) и эпик **#1**. Этапы 2 (identity), 3 (OAuth), 4 (workspace) и 5 (student) закрыты.

Последние коммиты:

```
9560dfa feat(workspace): add the workspace endpoints
de05034 feat(workspace): add the workspace use cases
180992d feat(workspace): persist workspaces and memberships
537747d feat(workspace): add the workspace domain and migration
9d2db6d feat(student): add the student directory endpoints
4d44968 feat(student): add the roster use cases
115ec17 feat(student): persist the tutor-student roster
b4182d5 feat(student): add the tutor-student roster domain and migration
4914117 feat(identity): add the tutor role dependency
b9388e0 refactor(core): share the use case base and add a pagination dependency
```

681 тест зелёный, `ruff check`, `ruff format --check`, `mypy src`, `alembic check` — чисто. Ничего не запушено.

Порядок этапов поменялся местами: workspace нельзя было закрыть без ростера (`StudentRosterPort` в джаве смотрит в student), поэтому student поехал вместе с ним.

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

База для ручной работы: `docker compose up -d`, слушает **localhost:5432**.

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
      auth/            register_user, login_user, refresh_token, oauth_login — файл на действие
      users/           get_current_user, update_user, change_password,
                       deactivate_user, reactivate_user, purge_deactivated_users
  infrastructure/
    db/models/         UserModel, TutorProfileModel, OAuthConnectionModel
    db/mappers/        синглтоны user_mapper, tutor_profile_mapper
    db/repositories/   SqlAlchemyUserRepository, SqlAlchemyTutorProfileRepository
    security/          PyJWTService, Argon2PasswordHasher, AuthCookieManager, FernetTokenEncryptor
  presentation/api/    dependencies.py (провайдеры + CurrentUserId/CurrentTutorId), router.py,
                       endpoints/{auth,oauth,user}.py, schemas/{auth,user}.py

student/                роcтер тьютора: кто у него учится
  domain/               TutorStudent, StudentStatus, TutorStudentRepository
  application/
    services/           StudentRosterQueryService — публичная проверка «есть в ростере»
    usecases/           add_student_to_roster, get_student_directory, get_student_detail,
                        update_student, archive_student, activate_student, ownership.py
  infrastructure/db/    TutorStudentModel, tutor_student_mapper, SqlAlchemyTutorStudentRepository
  presentation/api/     endpoints/student.py → /api/students

workspace/              класс тьютора и его состав
  domain/               Workspace, WorkspaceMembership, WorkspaceStatus, оба репозитория
  application/          dto/workspace.py, usecases/ — 9 файлов + ownership.py
  infrastructure/db/    WorkspaceModel, WorkspaceMembershipModel (таблица `workspace_student`)
  presentation/api/     endpoints/workspace.py → /api/workspaces
```

Общее: `src/lumen/core/` (config, db, errors, schemas, `usecase.py` с базой `UseCase`, `db/mapper.py` с `BaseMapper`, `deps.py` с `PageRequestDep`) и `src/lumen/shared/domain/` (ids, value_objects, mixins, `enums.py` с `CaseInsensitiveStrEnum`).

**Модули читают друг друга только через `application/services/`.** Провайдер для FastAPI лежит в `presentation/api/__init__.py` того модуля, которому сервис принадлежит: identity отдаёт `IdentityQueryServiceDep` и `CurrentTutorId`, student — `StudentRosterQueryServiceDep`. Ни один модуль не импортирует чужие репозитории, use case или сущности.

Тесты повторяют дерево исходников один в один, как `src/test` в джаве: `tests/identity/application/usecases/auth/test_login_user.py` тестирует `src/lumen/identity/application/usecases/auth/login_user.py`. Файл на модуль. Каталогов `unit/` и `integration/` нет — деление живёт маркером, который `pytest_collection_modifyitems` в `tests/conftest.py` вешает сам на всё, что просит фикстуру контейнера. Быстрый прогон — `pytest -m "not integration"` (2.9 с, Docker не нужен).

Фикстуры лежат в conftest самого глубокого каталога, которому они нужны: `tests/identity/conftest.py` — `user`/`make_user`, `tests/identity/application/conftest.py` — моки репозиториев и сервисов, ниже они переопределяются под нужды ветки. `--import-mode=importlib` обязателен: два `test_user.py` на разных путях в режиме prepend конфликтуют.

## Принятые решения и почему

Это то, что нельзя вывести из кода — при сомнении не переигрывать молча.

**Идентификаторы — `NewType` над `UUID`**, не классы-обёртки. mypy ловит подмену типа, в рантайме это обычный UUID, поэтому уходит прямо в SQLAlchemy и pydantic без разворачивания. Типы только на сущности (`UserId`, `WorkspaceId`, ...) — ролевых сужений вида `TutorId`/`StudentId` над `UserId` нет намеренно: обёртка в рантайме no-op, её гарантия держится на честности места вызова, а роль и так проверяется в рантайме (`get_current_tutor_id`, `role is Role.STUDENT`, проверка ростера). Где в одну сигнатуру идут два `UserId` подряд — аргументы keyword-only, это и закрывает подмену. ID-типы обязаны быть в `type_annotation_map` в `core/db/base.py`, иначе SQLAlchemy ругается депрекейшеном.

**Value objects — аннотированные типы, а не датаклассы.** Датакласс не умеет валидироваться из строки, которую отдаёт колонка БД, а сущности теперь pydantic. `Email` = `EmailStr` + strip + lower (без `str.lower` два написания адреса дадут два аккаунта). `PhoneNumber` = `pydantic-extra-types` с `number_format="E164"` — по умолчанию он пишет `tel:+48-22-...`, а джава писала E.164. `Timezone` удалён: pydantic валидирует `ZoneInfo` сам. `Money` остался моделью (сумма + валюта). Таблица ISO 4217 своя: в stdlib аналога `java.util.Currency` нет, а `pycountry` тяжёлый и не знает ANG/SLL/ZWL.

**Интерфейсы — `typing.Protocol` + `@abstractmethod`, реализации наследуют явно, префикса `I` нет.** Префикс `I` — конвенция C#/Java, PEP 8 её не знает. `@abstractmethod` обязателен: в `Protocol` тело `...` само по себе абстрактным метод не делает, и без декоратора забытый метод молча наследуется и возвращает `None` вместо ошибки. С ним поведение как у ABC — `TypeError` при создании объекта, — плюс структурная проверка остаётся доступной для моков. Проверено на опечатке в имени метода: ловится и в рантайме, и mypy.

**Сущности — pydantic с бизнес-методами.** Эталон держит сущности голыми, а логику в use case; пользователь выбрал гибрид, чтобы нельзя было забыть бампнуть `token_version` или деактивировать дважды. Джавовская пара «приватный конструктор + `reconstitute`» не нужна: конструктор датакласса/модели и есть реконструкция, id приходит из `default_factory`.

**Имена таблиц и колонок — ровно как в джаве**, включая зарезервированное `"user"`, чтобы питон мог смотреть в ту же базу. Имена констрейнтов — по питоновской конвенции из `NAMING_CONVENTION`, на запросы они не влияют.

**Одна миграция `6f87db5058ca`** вместо десяти Flyway-файлов — сразу итоговая схема. `oauth_connection` намеренно отложен до этапа OAuth, чтобы `alembic check` не видел расхождения с метаданными. Дальше миграция на модуль: `723caa3363a0` (oauth), `27ad5662b37b` (tutor_student), `e462d0e79531` (workspace + workspace_student).

**Портов и адаптеров между модулями нет.** В джаве и student, и workspace объявляли свой `IdentityPort` и держали адаптер, который звал `IdentityQueryService` и перекладывал `UserSummary` в идентичный по полям `UserInfo`; workspace держал ещё и `StudentRosterPort`. В питоне use case зависит от `IdentityQueryService`/`StudentRosterQueryService` напрямую. Порт в джаве окупался ради DI-контейнера и тестовых моков — здесь query service уже и есть публичная граница модуля, уже возвращает DTO, а `AsyncMock(spec=...)` мокает его без интерфейса. Четыре файла и один дублирующий DTO ушли.

**Мёртвый код не переносится.** `TutorStudentRepository.findByTutorIdAndStudentId` и `WorkspaceRepository.deleteById` в джаве никто не звал — их нет.

**Проверка владения — общая функция на модуль**, `application/usecases/ownership.py`. В джаве «загрузить, сверить tutorId, кинуть 404 или 403» скопировано в четыре use case student и в семь workspace; порядок проверок — часть контракта (сначала 404, потом 403), и расходиться копиям нельзя.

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
| Роль TUTOR на students/workspaces | `@PreAuthorize("hasRole('TUTOR')")` на контроллере | `CurrentTutorId` в сигнатуре эндпоинта | Тот же 403. Аннотации на класс в FastAPI нет, а зависимость проверяет роль один раз вместо повторов в каждом методе |
| `?status=` с мусором | 400, «Invalid status: X. Allowed values: ACTIVE, ARCHIVED» | 400, текст от pydantic | Код тот же, текст другой. Регистронезависимость сохранена (`CaseInsensitiveStrEnum`) — джава делала `toUpperCase()`, фронт мог слать `active` |
| `status` в `tutor_student` и `workspace` | без CHECK | CHECK на ACTIVE/ARCHIVED | Как уже сделано для `user.role` и `oauth_connection.provider`. Таблицы новые, ломать нечего |
| `PATCH /api/students/{id}` | пропущенные поля затираются в null | так же | Ведёт себя как PUT, но это наблюдаемое поведение — фронт на него мог опереться. Не трогал |

Контракт, который **менять нельзя**: camelCase в JSON, пути `/api/...` (не `/api/v1`, хоть в эталоне и так), куки `access_token` (path `/`, 900 c) и `refresh_token` (path `/api/auth`, 604800 c), HttpOnly + SameSite=Lax, claims JWT (`sub`/`email`/`role`/`type=access`; `sub`/`type=refresh`/`ver`), формат `ErrorResponse` с `Z` на конце таймстампа.

## Эндпоинты, которые уже отвечают

- `POST /api/auth/{register,login,refresh,change-password,logout}`, `GET /api/auth/google[/callback]`
- `GET|PUT|DELETE /api/users/me`, `POST /api/users/me/reactivate`
- `POST|GET /api/students`, `GET /api/students/{id}`, `PATCH /api/students/{id}[/archive|/activate]`
- `POST|GET /api/workspaces`, `GET|PATCH /api/workspaces/{id}`, `PATCH /api/workspaces/{id}/{archive,activate}`
- `POST|GET /api/workspaces/{id}/students`, `DELETE /api/workspaces/{id}/students/{studentId}`

Статусы и тела сверены с джавовскими контроллерами и закрыты интеграционными тестами в `tests/<module>/presentation/api/endpoints/`.

Аутентификация — зависимость `CurrentUserId`: сначала заголовок `Authorization: Bearer`, потом кука `access_token`, дальше только claims. В базу она **не ходит намеренно** — деактивированный юзер обязан достучаться до `/reactivate`, а проверка живости его бы заперла. `CurrentTutorId` — та же цепочка плюс проверка роли.

## Что дальше

**Этап 6 — финал.** Контракты import-linter (тикет #8, откладывать больше нечего — модулей три). Планировщик: `PurgeDeactivatedUsersUseCase` ждёт APScheduler, в джаве крон `0 0 3 * * *`. Scalar на `/docs`, README, удаление джава-дерева.

Закрыть тикеты #22–#25 — код OAuth в репозитории с прошлой сессии.

## Грабли

- **Имена каталогов обоих репозиториев — `lumen`**, поэтому docker compose давал им один проект и питон-стек ходил в базу джавы. Вылечено `name: lumen-py` и контейнерами `lumen-py-*` — не откатывать. Джавовский стек (`lumen-postgres` + том `lumen_postgres_data`) удалён 2026-08-10, поэтому порт снова 5432; дамп на всякий случай в `~/lumen-java-db-backup-2026-08-10.sql`.
- `src/lumen/py.typed` **обязателен**. Без него пакет не экспортирует типы, и mypy на любом внешнем файле выдаёт `missing library stubs or py.typed marker` — типобезопасность ID молча перестаёт работать за пределами `src`.
- В `setup-uv` плавающих мажорных тегов выше **v7** нет, v8/v9 существуют только как точные версии. В CI закреплено `astral-sh/setup-uv@v9.0.0`.
- `alembic check` — единственная защита от расхождения моделей и миграций. Гонять после каждой правки моделей.
- Интеграционные тесты иногда падают пачкой на старте контейнера. Прежде чем чинить — перезапустить и посмотреть настоящую ошибку через `--tb=short`, список `ERROR` в конце вывода её не показывает.
- Фикстуры `app`/`client`/`credentials`/`registered`/`signed_in` лежат в **корневом** `tests/conftest.py`, а не в conftest модуля: они поднимают всё приложение целиком, так что модулю не принадлежат, и нужны всем трём деревьям тестов.
- `POST /api/auth/register` отдаёт **201 с пустым телом** — id нового юзера из него не достать. В тестах, которым нужен id студента: зарегистрировать, залогиниться им, взять `GET /api/users/me`, залогиниться обратно тьютором.
- `validate_assignment=True` на `Workspace` — не украшение: без него присваивание в `update()` проходит мимо валидации, и пустое имя долетит до БД. У `User` в identity этого флага нет, там пусто ловится только схемой запроса.
- `session.execute(delete(...))` в стабах возвращает `Result` без `rowcount`. Считать через `.returning(...)`, а не кастом.

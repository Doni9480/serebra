# Serebra

Evidence-first платформа для анализа найма и ранних сигналов компаний. Текущий `v0.1`
реализует первый сквозной сценарий из спецификации:

```text
Telegram / Greenhouse / Vacancy JSON / GitHub / RSS / Atom
    → raw Document + content hash
    → normalized Vacancy / Repository / Publication
    → factual Event
    → period-over-period Signal
    → rule-based Hypothesis
    → weighted Evidence
```

LLM намеренно не участвует в подсчётах и confidence. Сырые тексты сохраняются, факты,
сигналы и гипотезы представлены разными сущностями, а каждый аналитический вывод содержит
проверяемые evidence-ссылки.

## Что уже работает

- компании и источники данных;
- дедупликация документов по external ID и SHA-256 содержимого;
- импорт вакансий пачками до 5000 записей;
- сбор вакансий из публичного Telegram-канала Jobs | DevKG (`@findwork`);
- извлечение компании, должности, зарплаты, валюты, локации и формата работы из DevKG-поста;
- загрузка полного описания из `JobPosting` JSON-LD карточки DevKG;
- раздельное хранение Telegram permalink и URL полной карточки;
- нормализация названий компаний для схлопывания регистра, кавычек, пробелов и пунктуации;
- обнаружение и безопасная консолидация уже существующих дублей компаний с dry-run;
- журнал перенаправлений со старых company ID на каноническую запись после слияния;
- регулярный DevKG polling как отдельный безопасно перезапускаемый процесс;
- возобновляемый исторический DevKG backfill с курсором Telegram message ID;
- сбор публичных репозиториев, языков, релизов и событий GitHub-организации через REST API;
- хранение полного GitHub JSON как raw document и нормализованного repository snapshot;
- GitHub-факты, repository/language/AI/release/push signals и межисточниковое evidence;
- сбор RSS/Atom с официальных сайтов и engineering-блогов;
- хранение исходного XML каждой публикации и нормализованных author/summary/content/categories;
- rule-based извлечение технологий и AI/ML-тематик из first-party публикаций;
- publication activity/topic/AI signals и межисточниковое evidence с вакансиями и GitHub;
- сравнение 2–10 компаний по найму и GitHub на одном временном окне;
- общий market list вакансий разных компаний;
- period-over-period market summary по ролям, навыкам, компаниям и географии;
- salary analytics с медианой, квартилями и ролями отдельно для каждой валюты;
- управляемые курсы валют с обязательной датой и источником;
- опциональный пересчёт зарплат в целевую валюту только по сохранённым курсам;
- журнал запусков collectors со статусом, длительностью, параметрами, метриками и ошибками;
- сбор полного публичного snapshot из Greenhouse Job Board API;
- жизненный цикл вакансии: `active`, `closed`, `first_seen_at`, `last_seen_at`, `closed_at`;
- факты `job_closing` и `job_reopening` при изменении snapshot;
- rule-based нормализация должности, seniority, department, remote type и skills;
- события `job_opening`;
- сравнение текущего периода с предыдущим периодом той же длины;
- сигналы hiring, AI hiring, technology, department и geography growth;
- гипотезы `strategic_hiring_focus`, `technology_shift` и `expansion`;
- confidence и граф `hypothesis_evidence` без генеративной модели;
- hiring/technology analytics и единый company timeline;
- responsive company dashboard с явным разделением facts и hypotheses;
- responsive market dashboard с трендами, зарплатами и состоянием collectors;
- SQLite для zero-config разработки и PostgreSQL/pgvector через Docker Compose;
- Alembic migration и API-тесты.

## Быстрый запуск

Требуется Python 3.13+ и [uv](https://docs.astral.sh/uv/).

```bash
uv sync
uv run alembic upgrade head
uv run uvicorn backend.main:app --reload
```

API будет доступно на `http://localhost:8000`, Swagger UI — на
`http://localhost:8000/docs`, health check — на `http://localhost:8000/health`.
По умолчанию используется локальный `serebra.db`. Настройки можно изменить через `.env`:

```bash
cp .env.example .env
```

Полный запуск с PostgreSQL:

```bash
docker compose up --build
```

## Демо-импорт

Команда создаст Acme при первом запуске, импортирует пример и сразу пересчитает intelligence:

```bash
uv run python -m scripts.ingest Acme examples/acme-vacancies.json --domain acme.example
```

После этого:

```bash
curl http://localhost:8000/api/v1/companies/1
curl http://localhost:8000/api/v1/companies/1/signals
curl http://localhost:8000/api/v1/companies/1/hypotheses
curl http://localhost:8000/api/v1/companies/1/timeline
```

Повторный импорт того же файла вернёт записи как `duplicates`, не создавая двойные события.
Ручной импорт не закрывает отсутствующие вакансии: закрытие разрешено только для полного snapshot
от collector-а.

## Telegram / DevKG collector

`@devkg` — канал сообщества, а вакансии публикуются в отдельном публичном канале
[`@findwork`](https://t.me/s/findwork). Collector читает web-preview без Telegram API key и
сохраняет Telegram permalink вместе с каноническим DevKG ID вида `j-22777`.

Получить последнюю страницу без записи в БД:

```bash
uv run python -m scripts.collect_devkg --pages 1 --limit 100 --preview
```

Собрать вакансии, автоматически создать компании и сохранить данные:

```bash
uv run python -m scripts.collect_devkg --pages 1 --limit 100
```

Из каждого подходящего сообщения извлекаются компания, должность, зарплатный диапазон, валюта,
город, remote type, дата, ссылка на Telegram-пост и ссылка на карточку DevKG. По умолчанию collector
также загружает JSON-LD полной карточки и извлекает исходное описание. Ошибка отдельной карточки не
роняет весь цикл: короткий Telegram-пост сохраняется как fallback, а следующий успешный polling
обогащает существующую запись. Повторные публикации схлопываются по DevKG job ID. Публичный preview
является скользящей лентой, а не полным списком активных позиций, поэтому его отсутствие в следующей
выборке намеренно не закрывает вакансию. Для быстрого запуска без карточек есть флаг
`--without-details` и API-поле `include_details=false`.

Для последовательной загрузки более старых публикаций collector принимает `before_message_id` и
возвращает `next_before_message_id`. Готовая команда backfill сохраняет каждую порцию отдельно и
обновляет курсор в журнале запусков:

```bash
uv run python -m scripts.backfill_devkg --batch-pages 10 --max-batches 20
```

Если процесс был прерван, возьмите `next_before_message_id` из метрик запуска и продолжите:

```bash
uv run python -m scripts.backfill_devkg \
  --start-before-message-id 58000 \
  --batch-pages 10 \
  --max-batches 20
```

Повторное прохождение того же диапазона безопасно: документы схлопываются по DevKG ID и hash.

Однократный polling, подходящий для cron/systemd timer:

```bash
uv run python -m scripts.poll_devkg --once
```

Постоянный процесс с интервалом 15 минут:

```bash
uv run python -m scripts.poll_devkg --interval-seconds 900
```

В Docker Compose процесс `devkg-poller` запускается автоматически после готовности API. Интервал,
глубина ленты, лимит и число параллельных запросов карточек настраиваются переменными
`SEREBRA_DEVKG_*` из `.env.example`.

Каждый API-, CLI- и polling-запуск сохраняется в `collector_runs`. Неуспешная загрузка или ошибка
импорта получает статус `failed` и текст ошибки; успешный цикл сохраняет количество найденных,
импортированных и продублированных записей. Идентификатор запуска возвращается в ответе collector-а.

Через API:

```bash
curl -X POST http://localhost:8000/api/v1/collectors/devkg \
  -H 'Content-Type: application/json' \
  -d '{"pages":1,"limit":100,"persist":true,"before_message_id":59000}'

curl 'http://localhost:8000/api/v1/market/vacancies?status=active&limit=100'
curl 'http://localhost:8000/api/v1/market/summary?days=30&limit=10'
curl 'http://localhost:8000/api/v1/market/salaries?days=90&limit=10'
curl 'http://localhost:8000/api/v1/collector-runs?limit=20'
```

Market Dashboard доступен на `http://localhost:8000/market`. Зарплаты намеренно агрегируются
отдельно по KGS, USD, EUR и другим валютам: система не пересчитывает их по неявному или устаревшему
курсу. Для одной валюты можно передать, например, `currency=KGS`.

Для доказуемого пересчёта сначала сохраните курс с датой и источником:

```bash
curl -X POST http://localhost:8000/api/v1/exchange-rates \
  -H 'Content-Type: application/json' \
  -d '{
    "base_currency":"USD",
    "quote_currency":"KGS",
    "rate":"87.50",
    "effective_at":"2026-08-27T00:00:00+06:00",
    "source":"НБКР",
    "source_url":"https://www.nbkr.kg/"
  }'

curl 'http://localhost:8000/api/v1/exchange-rates?base_currency=USD&quote_currency=KGS'
curl 'http://localhost:8000/api/v1/market/salaries?days=90&target_currency=KGS'
```

Пересчёт использует последнюю котировку не позже конца анализируемого периода. В ответе остаются
исходные распределения по валютам, а сводное распределение содержит применённые курсы и список
валют, исключённых из расчёта из-за отсутствия подходящей котировки. Обратная валютная пара также
поддерживается и явно помечается в ответе.

## Консолидация компаний

Варианты имени сравниваются по консервативному ключу без учёта регистра, пробелов и пунктуации.
Новые дубли блокируются в API и CLI. Существующие группы сначала нужно просмотреть:

```bash
curl http://localhost:8000/api/v1/companies/duplicates

curl -X POST http://localhost:8000/api/v1/companies/consolidate \
  -H 'Content-Type: application/json' \
  -d '{"apply":false,"recalculate_days":90}'
```

Для применения требуется явное `apply=true`. Канонической становится самая ранняя запись; источники,
документы, вакансии, факты и collector runs переносятся, точные дубли документов устраняются, а
signals/hypotheses пересчитываются. Старые company ID продолжают разрешаться через журнал слияний.

```bash
curl -X POST http://localhost:8000/api/v1/companies/consolidate \
  -H 'Content-Type: application/json' \
  -d '{"apply":true,"recalculate_days":90}'
```

## Greenhouse collector

Для публичной Greenhouse-доски нужен только `board_token` из URL. GET-методы
[Greenhouse Job Board API](https://docs.greenhouse.io/job-board.html) не требуют ключа доступа.

```bash
uv run python -m scripts.collect Acme acme --domain acme.example --days 30
```

Первый запуск создаёт вакансии и события открытия. При следующих запусках collector обновляет
`last_seen_at`, закрывает исчезнувшие вакансии и повторно активирует вернувшиеся. Перед закрытием
система проверяет, что `meta.total` Greenhouse совпадает с числом полученных записей, поэтому
неполный ответ не превращается в ложную волну закрытий.

То же через API:

```bash
curl -X POST http://localhost:8000/api/v1/companies/1/vacancies/collect/greenhouse \
  -H 'Content-Type: application/json' \
  -d '{"board_token":"acme","recalculate_days":30}'
```

Dashboard после импорта доступен на `http://localhost:8000/company/1`.

## GitHub collector

Collector использует публичные endpoints GitHub REST API для
[репозиториев](https://docs.github.com/en/rest/repos/repos),
[релизов](https://docs.github.com/en/rest/releases/releases) и
[публичных событий организации](https://docs.github.com/en/rest/activity/events). Токен не
обязателен для публичных данных, но `SEREBRA_GITHUB_TOKEN` повышает доступный rate limit. Токен
никогда не сохраняется в параметрах или метриках запуска.

```bash
uv run python -m scripts.collect_github 1 acme \
  --max-repositories 500 \
  --max-releases-per-repository 20 \
  --max-events 100 \
  --days 90
```

То же через API:

```bash
curl -X POST http://localhost:8000/api/v1/companies/1/collectors/github \
  -H 'Content-Type: application/json' \
  -d '{
    "organization":"acme",
    "max_repositories":500,
    "include_languages":true,
    "include_releases":true,
    "include_events":true,
    "max_releases_per_repository":20,
    "max_events":100,
    "recalculate_days":90
  }'

curl http://localhost:8000/api/v1/companies/1/github/repositories
curl 'http://localhost:8000/api/v1/companies/1/github/technologies?days=90'
```

Каждый repository snapshot сохраняется и как полный исходный JSON, и как нормализованная запись.
`repository_created`, `repository_archived`, `repository_unavailable`,
`repository_reappeared`, `github_release` и нормализованные публичные GitHub events остаются
наблюдаемыми фактами. Черновики релизов не импортируются. Fork-репозитории доступны через API, но
не участвуют в технологических сигналах и запросах релизов. Частичные ошибки дополнительных
release/event-запросов записываются в метрики запуска и не уничтожают корректный repository
snapshot. Публичная лента GitHub не является real-time источником, поэтому push-сигнал описывает
только наблюдаемую публичную активность.

Совпадение растущей технологии в вакансиях и GitHub создаёт гипотезу с двумя независимыми
evidence-источниками и отдельным source-diversity bonus. Рост релизов или публичных push-событий
создаёт отдельную осторожную гипотезу о возможном усилении активности поставки.

## Официальные сайты и engineering-блоги

Collector принимает публичный RSS или Atom feed. Тип источника задаётся явно, чтобы evidence не
смешивал официальный newsroom и технический блог:

```bash
uv run python -m scripts.collect_web_feed \
  1 engineering_blog https://engineering.example.com/feed.xml \
  --max-entries 200 --days 90
```

То же через API:

```bash
curl -X POST http://localhost:8000/api/v1/companies/1/collectors/web-feed \
  -H 'Content-Type: application/json' \
  -d '{
    "feed_url":"https://engineering.example.com/feed.xml",
    "source_kind":"engineering_blog",
    "max_entries":200,
    "recalculate_days":90
  }'

curl 'http://localhost:8000/api/v1/companies/1/publications?source_kind=engineering_blog'
curl 'http://localhost:8000/api/v1/companies/1/publication-topics?days=90'
```

Поддерживаются `engineering_blog` и `official_website`. Исходный XML каждой записи остаётся в
`documents`; отдельно сохраняются очищенный текст, автор, категории, вычисленные rule-based темы и
признак отсутствующей даты. Публикация без даты остаётся наблюдаемым фактом, но использует время
первого сбора и получает пониженную confidence.

Collector не загружает произвольные страницы из записи feed-а. URL feed-а проверяется перед каждым
redirect: localhost, private/special-use IP, credentials и нестандартные порты запрещены; DNS должен
разрешаться только в публичные адреса. Размер XML ограничен переменной
`SEREBRA_WEB_FEED_MAX_RESPONSE_BYTES`.

Рост общей частоты публикаций, AI/ML-тематики или конкретной технологии создаёт отдельный сигнал.
First-party публикации считаются более осторожным evidence, чем вакансии: они могут подтвердить
межисточниковую гипотезу, но сами по себе не доказывают внедрение технологии или изменение бизнеса.

## Сравнение компаний

Страница `http://localhost:8000/compare` сравнивает две компании. API поддерживает от 2 до 10
компаний и использует общую последнюю наблюдаемую дату для всех участников:

```bash
curl 'http://localhost:8000/api/v1/compare/companies?company_ids=1&company_ids=2&days=30'
```

Ответ включает динамику найма, новых репозиториев, релизов, публичных push-событий и AI/ML,
объединённые технологии из вакансий и новых репозиториев, а также сильнейшие сигнал и гипотезу.

## Основные endpoints

| Method | Path | Назначение |
|---|---|---|
| `POST` | `/api/v1/companies` | Создать компанию |
| `GET` | `/api/v1/companies` | Список и поиск компаний |
| `GET` | `/api/v1/companies/{id}` | Профиль и счётчики |
| `GET` | `/api/v1/companies/duplicates` | Группы возможных дублей компаний |
| `POST` | `/api/v1/companies/consolidate` | Dry-run или применение консолидации |
| `POST` | `/api/v1/companies/{id}/vacancies/import` | Импорт и пересчёт |
| `POST` | `/api/v1/companies/{id}/vacancies/collect/greenhouse` | Полный Greenhouse snapshot |
| `GET` | `/api/v1/companies/{id}/vacancies?status=active` | Вакансии и lifecycle |
| `POST` | `/api/v1/companies/{id}/collectors/github` | Публичный GitHub snapshot компании |
| `GET` | `/api/v1/companies/{id}/github/repositories` | Нормализованные GitHub-репозитории |
| `GET` | `/api/v1/companies/{id}/github/technologies` | Динамика языков новых репозиториев |
| `POST` | `/api/v1/companies/{id}/collectors/web-feed` | Собрать RSS/Atom сайта или engineering-блога |
| `GET` | `/api/v1/companies/{id}/publications` | Нормализованные first-party публикации |
| `GET` | `/api/v1/companies/{id}/publication-topics` | Динамика тематик публикаций |
| `GET` | `/api/v1/compare/companies` | Сравнение 2–10 компаний на общем периоде |
| `POST` | `/api/v1/collectors/devkg` | Сбор вакансий из `@findwork` |
| `GET` | `/api/v1/market/vacancies` | Общий список вакансий разных компаний |
| `GET` | `/api/v1/market/summary` | Тренды рынка за два равных периода |
| `GET` | `/api/v1/market/salaries` | Зарплаты по валютам и опциональный доказуемый пересчёт |
| `POST` | `/api/v1/exchange-rates` | Сохранить датированный курс с источником |
| `GET` | `/api/v1/exchange-rates` | Просмотреть сохранённые курсы |
| `GET` | `/api/v1/collector-runs` | История и состояние collectors |
| `GET` | `/api/v1/collector-runs/{id}` | Диагностика отдельного запуска |
| `GET` | `/api/v1/companies/{id}/events` | Наблюдаемые факты |
| `GET` | `/api/v1/companies/{id}/signals` | Агрегированные изменения |
| `GET` | `/api/v1/companies/{id}/hypotheses` | Гипотезы вместе с evidence |
| `GET` | `/api/v1/companies/{id}/hiring` | Динамика найма |
| `GET` | `/api/v1/companies/{id}/technologies` | Тренды навыков |
| `GET` | `/api/v1/companies/{id}/timeline` | Единая временная шкала |
| `GET` | `/api/v1/hypotheses/{id}/evidence` | Проверка конкретного вывода |

Период аналитики привязан к последней дате в импортированном наборе, а не к текущим часам.
Это позволяет одинаково анализировать как свежие, так и исторические выгрузки.

## Проверки

```bash
uv run ruff check .
uv run ruff format --check .
uv run pytest -q
```

Следующий продуктовый срез: пресс-релизы, внешние новости и публичные посты как дополнительные
независимые источники доказательств.

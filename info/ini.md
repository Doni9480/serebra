# Company & Job Market Intelligence Platform

## 1. Общая идея

**Company & Job Market Intelligence Platform** — платформа для анализа:

1. рынка вакансий в целом;
2. конкретных компаний;
3. косвенных сигналов о компаниях;
4. технологических трендов;
5. изменений найма;
6. географической экспансии;
7. изменений бизнес-фокуса компаний.

Система собирает открытые данные из различных источников:

- вакансии;
- GitHub;
- официальные сайты компаний;
- engineering-блоги;
- пресс-релизы;
- новости;
- публичные посты компаний;
- продуктовые анонсы;
- документация;
- другие публичные источники.

Главная задача системы — не просто показать опубликованные данные, а определить:

> **Что меняется на рынке или внутри конкретной компании, насколько этот вывод вероятен и какие данные его подтверждают.**

Например:

```text
Компания резко увеличила количество вакансий ML Engineer,
начала нанимать MLOps-инженеров,
создала AI-related repositories
и стала значительно чаще публиковать материалы об AI.
```

Система может сформировать гипотезу:

```text
AI investment increasing

Confidence: 87%
```

И обязательно показать доказательства:

```text
Evidence:

├── AI vacancies: +63%
├── 18 новых ML вакансий
├── 5 новых MLOps вакансий
├── AI mentions: 12 → 31 / month
└── 2 новых AI repositories
```

---

# 2. Позиционирование

Краткое описание продукта:

> **Платформа конкурентной и рыночной аналитики, которая по вакансиям и другим открытым цифровым следам компаний обнаруживает изменения в найме, технологиях, географии и бизнес-фокусе, превращая их в проверяемые сигналы и гипотезы.**

Упрощённое позиционирование:

> **Bloomberg Terminal для hiring и company signals.**

Вместо финансовых котировок система отслеживает:

- вакансии;
- профессии;
- навыки;
- технологии;
- зарплаты;
- команды;
- найм;
- географию;
- GitHub-активность;
- публичную активность;
- продуктовые изменения;
- изменения поведения компаний.

---

# 3. Главная концепция

Система должна работать по принципу:

```text
Собираем данные
      ↓
Сохраняем историю
      ↓
Нормализуем данные
      ↓
Выделяем события
      ↓
Считаем изменения
      ↓
Обнаруживаем сигналы
      ↓
Связываем независимые сигналы
      ↓
Формируем гипотезы
      ↓
Рассчитываем confidence
      ↓
Привязываем evidence
      ↓
AI объясняет результат пользователю
```

Главный принцип:

> **Не просто искать информацию о компании, а обнаруживать изменения раньше, связывать слабые сигналы между собой и всегда показывать, почему система пришла к своему выводу.**

---

# 4. Основные режимы продукта

Платформа состоит из двух крупных направлений:

```text
Company & Job Market Intelligence
│
├── Job Market Intelligence
│
└── Company Intelligence
```

---

# 5. Job Market Intelligence

Первый режим предназначен для анализа рынка вакансий в целом.

Система позволяет анализировать:

- количество вакансий;
- динамику рынка;
- профессии;
- навыки;
- технологии;
- зарплаты;
- seniority;
- опыт;
- тип занятости;
- remote / hybrid / office;
- страны;
- города;
- компании;
- индустрии;
- изменения во времени.

Пример:

```text
Backend vacancies       +12%
AI / ML                 +41%
Rust demand             +27%
PHP demand               -8%
```

---

## 5.1. Быстрорастущие профессии

Например:

```text
Fastest Growing Roles

1. AI Engineer
2. MLOps Engineer
3. Data Engineer
4. Security Engineer
5. Platform Engineer
```

---

## 5.2. Технологические тренды

Например:

```text
PyTorch        +43%
Rust           +31%
Kubernetes     +19%
Go             +14%
PHP             -8%
```

---

## 5.3. Возможные пользовательские запросы

Пользователь сможет спрашивать:

> Какие технологии сейчас быстрее всего растут?

> Какие компании начали активно нанимать Rust-разработчиков?

> Где вырос спрос на Flutter?

> Какие backend-технологии становятся популярнее?

> Какие профессии сильнее всего выросли за последние 6 месяцев?

> Где самые высокие зарплаты Python-разработчиков?

---

# 6. Company Intelligence

Второй режим предназначен для анализа конкретной компании.

Пользователь выбирает компанию:

```text
Stripe
Google
Cloudflare
Revolut
Microsoft
OpenAI
...
```

И получает аналитический профиль.

Например:

```text
ACME
──────────────────────────────

Hiring activity       +28%
Engineering hiring    +17%
AI hiring             +83%
Sales hiring           +9%

Open vacancies         742

Growing technologies:

↑ PyTorch
↑ Rust
↑ Kubernetes

Declining:

↓ PHP
```

Но основная ценность находится глубже — в Intelligence Signals.

---

# 7. Intelligence Signals

Система должна обнаруживать изменения в поведении компании.

Например:

```text
HIGH
AI investment increasing
Confidence: 89%

MEDIUM
Possible Middle East expansion
Confidence: 72%

MEDIUM
Backend technology shift
Confidence: 68%
```

Каждый сигнал должен иметь:

- название;
    
- описание;
    
- confidence;
    
- период;
    
- evidence;
    
- источники;
    
- используемые метрики.
    

При открытии сигнала пользователь видит:

```text
AI investment increasing

Confidence: 89%

Evidence:

✓ AI-related vacancies +63%
✓ 18 новых ML вакансий
✓ 5 новых MLOps вакансий
✓ AI mentions выросли с 12 до 31 в месяц
✓ появились новые AI repositories
```

---

# 8. Facts vs Hypotheses

Одно из самых важных правил системы:

```text
FACT ≠ HYPOTHESIS
```

Система должна чётко разделять наблюдаемые факты и аналитические выводы.

Например нельзя утверждать:

> Компания создаёт новый AI-продукт.

если прямых подтверждений нет.

Можно сказать:

> Наблюдается сильный сигнал увеличения инвестиций компании в AI.

И показать:

```text
Confidence: 82%
```

с набором доказательств.

---

# 9. Источники данных

В перспективе система может работать с:

- вакансиями;
    
- GitHub;
    
- company career pages;
    
- официальными сайтами;
    
- engineering blogs;
    
- press releases;
    
- news;
    
- public social posts;
    
- product releases;
    
- documentation;
    
- open-source activity.
    

Архитектурно:

```text
Vacancies ──────┐
GitHub ─────────┤
News ───────────┤
Social ─────────┤
Websites ───────┤
Blogs ──────────┤
Press Releases ─┘
       │
       ▼
   Documents
       │
       ▼
     Events
       │
       ▼
    Signals
       │
       ▼
  Hypotheses
       │
       ▼
Company Intelligence
```

---

# 10. Анализ вакансий

Вакансии должны стать первым и главным источником данных для MVP.

Для каждой вакансии желательно сохранять:

```text
Vacancy
├── id
├── title
├── normalized_title
├── company
├── location
├── country
├── salary_from
├── salary_to
├── currency
├── skills[]
├── seniority
├── experience
├── department
├── employment_type
├── remote_type
├── description
├── source
├── source_url
├── published_at
└── collected_at
```

---

# 11. Нормализация профессий

Одна и та же профессия может называться десятками способов.

Например:

```text
Python Developer
Python Backend Engineer
Backend Python Developer
Software Engineer — Python
Python API Engineer
```

Нужно привести к общей сущности:

```text
Backend Developer
```

А seniority:

```text
Junior Software Engineer → Junior
Software Engineer II     → Middle
Sr. Backend Engineer     → Senior
Staff Engineer           → Staff
Principal Developer      → Principal
```

Без этого статистика будет сильно искажаться.

---

# 12. Skills Extraction

Например исходный текст вакансии:

```text
Senior Backend Engineer

We are looking for someone experienced with
Python, FastAPI, PostgreSQL, Redis, Docker and AWS.
```

После обработки:

```json
{
  "position": "Backend Developer",
  "seniority": "Senior",
  "skills": [
    "Python",
    "FastAPI",
    "PostgreSQL",
    "Redis",
    "Docker",
    "AWS"
  ]
}
```

---

# 13. Косвенный анализ компаний

Это одна из наиболее важных частей проекта.

Главная идея:

> Анализировать не только то, что компания говорит напрямую, но и изменения её поведения.

Например наблюдаются:

```text
+ 14 вакансий ML Engineer
+ 6 вакансий MLOps
+ 3 вакансии AI Product Manager

В требованиях появились:

CUDA
PyTorch
vLLM
RAG

Компания чаще пишет об AI.

На GitHub появились inference repositories.
```

Система формирует сигнал:

```text
AI investment signal

████████████████░░░

Confidence: HIGH
```

---

# 14. Сигналы из вакансий

## 14.1. Hiring Velocity

Можно отслеживать:

- сколько вакансий появляется;
    
- сколько исчезает;
    
- как быстро они появляются;
    
- сколько вакансий остаётся открытыми;
    
- как меняется скорость найма.
    

---

## 14.2. Department Growth

Например:

```text
Engineering +42%
Sales       +13%
Marketing    -7%
HR          +60%
```

Это может показывать изменение приоритетов компании.

---

## 14.3. Technology Changes

Например:

```text
Rust       +63%
Go         +17%
Python      +8%
PHP        -21%
```

Это может быть сигналом технологического сдвига.

---

## 14.4. Geographic Expansion

Например:

```text
Dubai vacancies

January      2
February     3
March       11
April       26
```

На основе этого можно сформировать:

```text
Possible Middle East expansion
```

---

# 15. Примеры косвенных сигналов

```text
Engineering hiring ↑
→ возможно масштабирование продукта
```

```text
Sales hiring ↑
→ возможно коммерческое расширение
```

```text
Recruiter / HR hiring ↑
→ возможно подготовка к большой волне найма
```

```text
Security engineers ↑
→ возможные инвестиции в security / compliance
```

```text
CUDA / inference / ML infrastructure ↑
→ возможный рост AI infrastructure investment
```

```text
Regional sales + local engineering ↑
→ возможная географическая экспансия
```

Все подобные выводы должны считаться гипотезами.

---

# 16. Анализ публичных постов

Система в будущем сможет анализировать:

- официальные company posts;
    
- engineering posts;
    
- product announcements;
    
- conference announcements;
    
- hiring posts;
    
- partnership announcements;
    
- публичные сообщения руководства.
    

Например:

```text
We're expanding our payments team in Dubai
and looking for backend and compliance engineers.
```

После extraction:

```json
{
  "events": [
    {
      "type": "geographic_expansion",
      "location": "Dubai",
      "confidence": 0.88
    },
    {
      "type": "team_expansion",
      "department": "Payments",
      "confidence": 0.94
    }
  ]
}
```

---

# 17. Анализ изменения поведения

Важно анализировать не отдельные публикации, а динамику.

Например:

```text
              Jan Feb Mar Apr May Jun Jul Aug

AI mentions     2   1   3   2   4   8  17  24
AI vacancies    3   4   4   5   7  12  19  26
```

Одновременный рост нескольких независимых метрик является более сильным сигналом, чем отдельная публикация.

---

# 18. GitHub Intelligence

Для технологических компаний GitHub может стать очень важным источником.

Можно анализировать:

- repositories;
    
- repository creation;
    
- commits;
    
- releases;
    
- languages;
    
- contributors;
    
- topics;
    
- stars;
    
- forks;
    
- technology migration;
    
- появление новых проектов.
    

Например:

```text
Vacancies:
Rust ↑

GitHub:
Rust repositories ↑

Engineering Blog:
"We're rewriting our networking layer"

Product:
Performance improvements
```

Система может сформировать:

```text
Technology shift

Rust adoption               HIGH
Backend modernization       HIGH
Networking infrastructure   MEDIUM
```

---

# 19. Company Timeline

Каждая компания должна иметь временную шкалу изменений.

Например:

```text
ACME — Intelligence Timeline

JAN
│
├── +14 Backend vacancies
│
FEB
│
├── New hiring location: Dubai
├── Dubai hiring +180%
│
MAR
│
├── New AI-related vacancies
│
APR
│
├── AI mentions +240%
├── New ML repository
│
MAY
│
├── 8 MLOps positions
│
└── AI investment signal → HIGH
```

Временные интервалы:

```text
24H | 7D | 30D | 3M | 6M | 1Y | 3Y
```

Таким образом пользователь получает историю эволюции компании.

---

# 20. Company Comparison

Платформа должна позволять сравнивать компании.

Например:

```text
                 Stripe   Revolut   Klarna

Hiring            +14%      +31%      -4%
AI                  ↑↑        ↑↑↑       ↑
Backend              →         ↑        ↓
Security             ↑         ↑↑       →
Expansion            US        UAE      EU
```

Пользователь сможет спрашивать:

> Какие fintech-компании быстрее всего увеличивают AI hiring?

> Какие компании начали активно нанимать Rust-разработчиков?

> Какие компании расширяются в UAE?

> Какие компании увеличивают security teams?

---

# 21. Early Signal Detection

Одна из потенциально самых ценных функций платформы.

Например:

```text
+ региональные вакансии
+ локализация сайта
+ Regional Sales Manager
+ публичные упоминания региона
```

↓

```text
Possible geographic expansion

Confidence: 76%
```

Или:

```text
+ CUDA вакансии
+ ML Platform Engineers
+ inference repository
+ AI Product Managers
```

↓

```text
Possible new AI initiative

Confidence: 82%
```

Главная цель:

> **Обнаруживать изменения раньше, чем они становятся очевидными.**

---

# 22. Evidence Graph

Один из ключевых архитектурных элементов.

Необходимо избегать архитектуры:

```text
Company
  ↓
LLM
  ↓
Answer
```

Вместо этого:

```text
Company
   │
   ▼
Documents
   │
   ▼
Events
   │
   ▼
Signals
   │
   ▼
Hypotheses
   │
   ▼
Evidence
```

Пример:

```text
              12 AI vacancies ───┐
                                 │
               6 MLOps roles ────┤
                                 │
Company ─── AI posts increased ──┼──► AI investment ↑
                                 │
              New AI repo ───────┤
                                 │
           CUDA demand ↑ ────────┘
```

---

# 23. Базовая модель данных

Основная цепочка:

```text
Company
   ↓
Document
   ↓
Event
   ↓
Signal
   ↓
Hypothesis
   ↓
Evidence
```

---

# 24. Таблица `companies`

```text
companies
---------
id
name
domain
description
industry
country
created_at
updated_at
```

---

# 25. Таблица `sources`

```text
sources
-------
id
company_id

type
platform
url

created_at
updated_at
```

Типы:

```text
vacancy
social
github
news
website
blog
press_release
```

---

# 26. Таблица `documents`

Здесь хранятся исходные данные.

```text
documents
---------
id
company_id
source_id

external_id
url
title

raw_text

published_at
collected_at

content_hash

created_at
updated_at
```

Очень важно сохранять исходный текст.

Нельзя делать:

```text
RAW
 ↓
AI
 ↓
JSON
 ↓
RAW удалили
```

Правильно:

```text
RAW
 ├── original text
 ├── source
 ├── URL
 ├── timestamp
 └── hash
        │
        ▼
 processed data
```

Это позволит позже повторно обработать старые данные более новой моделью.

---

# 27. Таблица `events`

`Event` — наблюдаемое событие.

```text
events
------
id
company_id
document_id

event_type
event_date

properties JSONB

confidence
extractor_version

created_at
updated_at
```

Например:

```json
{
  "event_type": "job_opening",
  "properties": {
    "role": "ML Engineer",
    "skills": [
      "Python",
      "CUDA",
      "PyTorch"
    ],
    "seniority": "Senior",
    "location": "Dubai"
  }
}
```

Типы событий:

```text
job_opening
job_closed
repository_created
product_release
geographic_expansion
team_expansion
technology_mention
executive_hire
technology_adoption
partnership
office_opening
```

---

# 28. Таблица `signals`

`Signal` — агрегированное изменение.

Например:

```text
Events:

January      3 ML vacancies
February     5
March       17
```

↓

```text
Signal:

AI_HIRING_GROWTH = +240%
```

Таблица:

```text
signals
-------
id
company_id

signal_type

period_start
period_end

value
baseline_value
change_percent

confidence

metadata JSONB

created_at
updated_at
```

---

# 29. Таблица `hypotheses`

`Hypothesis` — аналитическая интерпретация нескольких сигналов.

```text
hypotheses
----------
id
company_id

type
title
description

confidence

period_start
period_end

model_version

created_at
updated_at
```

Примеры:

```text
technology_shift
geographic_expansion
ai_investment_growth
hiring_acceleration
hiring_slowdown
new_business_focus
security_investment
product_expansion
```

---

# 30. Таблица `hypothesis_evidence`

```text
hypothesis_evidence
-------------------
hypothesis_id
signal_id
weight
created_at
```

Это позволяет проверить любой вывод системы.

---

# 31. Confidence Engine

Confidence нельзя полностью доверять LLM.

Лучше рассчитывать его программно.

Пример формулы:

```text
confidence =

source_quality       × 0.25
+
evidence_count       × 0.20
+
source_diversity     × 0.25
+
temporal_consistency × 0.20
+
model_confidence     × 0.10
```

Пример весов источников:

```text
официальный сайт       0.95
официальная вакансия   0.95
GitHub organization    0.85
официальный social     0.85
новостной источник     0.70
форум                  0.40
случайный пост         0.30
```

Чем больше независимых подтверждений, тем сильнее сигнал.

---

# 32. AI-архитектура

Проекту не нужна огромная LLM.

Лучше использовать:

```text
Small LLM
+
Embeddings
+
SQL
+
Statistics
+
Rules
+
Time Series
```

---

# 33. Основная LLM

Подходящие компактные модели:

|Модель|Размер|Основные задачи|
|---|--:|---|
|Qwen3 1.7B|1.7B|extraction, classification, normalization|
|Qwen3 4B|4B|более сложный analysis и summarization|
|Phi-4 Mini|~3.8B|structured reasoning|
|Gemma 3 1B|1B|дешёвый inference|

На старте можно использовать:

```text
Qwen3 1.7B
```

Позже:

```text
Qwen3 4B
```

---

# 34. Задачи LLM

LLM можно использовать для:

- entity extraction;
    
- skills extraction;
    
- seniority classification;
    
- title normalization;
    
- vacancy classification;
    
- post classification;
    
- event extraction;
    
- relationship extraction;
    
- summarization;
    
- explanation generation;
    
- structured JSON generation.
    

LLM не должна использоваться для обычной статистики и подсчётов.

---

# 35. Embedding Model

Для embeddings можно использовать:

```text
Qwen3-Embedding-0.6B
```

Основные задачи:

- semantic search;
    
- похожие вакансии;
    
- похожие компании;
    
- clustering;
    
- RAG;
    
- matching;
    
- semantic deduplication;
    
- поиск похожих событий;
    
- тематическая группировка документов.
    

---

# 36. Semantic Search

Например пользователь пишет:

```text
React разработчик с опытом fintech
```

Система может найти:

```text
Frontend Engineer
Senior JS Developer
React / TypeScript Engineer
Fintech UI Developer
```

Даже если точной фразы пользователя нет в вакансии.

---

# 37. RAG

Например пользователь спрашивает:

> Почему система считает, что ACME усиливает AI-направление?

Pipeline:

```text
Question
   ↓
Embedding
   ↓
Vector Search
   ↓
Relevant Documents
   ↓
Relevant Signals
   ↓
Evidence
   ↓
LLM
   ↓
Answer
```

---

# 38. AI Analyst

Поверх аналитической системы можно сделать AI-интерфейс.

Пользователь спрашивает:

> Что изменилось в компании за последние три месяца?

Backend сначала собирает структурированные данные:

```json
{
  "hiring": {},
  "technology_trends": {},
  "geography": {},
  "social_signals": {},
  "github_signals": {},
  "events": [],
  "signals": [],
  "hypotheses": []
}
```

И только после этого LLM формирует человеческое объяснение.

---

# 39. Правильное использование LLM

Не нужно делать:

```text
100 000 вакансий
       ↓
      LLM
       ↓
"Что происходит?"
```

Правильная схема:

```text
100 000 вакансий
       ↓
     SQL
       ↓
Statistics
       ↓
Time Series
       ↓
Signals
       ↓
Selected Evidence
       ↓
Small LLM
       ↓
Explanation
```

Это позволяет маленькой модели выдавать гораздо более качественные результаты.

---

# 40. Hypothesis Engine

Первую версию Hypothesis Engine можно реализовать на правилах.

Например:

```python
if (
    ai_hiring_growth > 0.5
    and ai_job_count >= 10
    and ai_social_mentions_growth > 0.3
):
    hypothesis = {
        "type": "ai_investment_growth",
        "confidence": "high"
    }
```

Архитектура:

```text
Evidence
   ↓
Deterministic Rules
   ↓
Hypothesis
   ↓
LLM Explanation
```

Это намного надёжнее:

```text
LLM
 ↓
"Придумай, что происходит"
```

---

# 41. Fine-Tuning

На первом этапе fine-tuning не нужен.

Сначала:

```text
Qwen3 1.7B
+
Prompt Engineering
+
Structured JSON Output
```

Параллельно нужно собирать собственный dataset.

---

# 42. Dataset для будущего обучения

Таблица:

```text
training_examples
-----------------
id
document_id

input_text

predicted_json
corrected_json

model
model_version
prompt_version

approved

created_at
updated_at
```

Пример:

```json
{
  "input": "Senior Java Developer. Spring Boot, Kafka...",
  "output": {
    "title": "Backend Developer",
    "seniority": "Senior",
    "skills": [
      "Java",
      "Spring Boot",
      "Kafka"
    ]
  }
}
```

Начальный объём:

```text
500–2000 проверенных примеров
```

После:

```text
5 000
10 000
20 000+
```

Качество данных важнее количества.

---

# 43. LoRA / QLoRA

Вместо полного fine-tuning лучше использовать:

```text
Qwen3 Base Model
       +
     QLoRA
       +
Company Intelligence Dataset
```

Получаем:

```text
Qwen3-1.7B
+
job-intelligence-lora
```

Это позволит сделать собственную специализированную модель без полного обучения всех параметров.

---

# 44. Collector Architecture

Все collectors желательно привести к единому интерфейсу.

Например:

```python
class Collector:
    async def collect(self, company):
        ...
```

Результат:

```python
RawDocument(
    company_id=...,
    source="...",
    external_id="...",
    url="...",
    title="...",
    text="...",
    published_at=...
)
```

В дальнейшем:

```text
VacancyCollector
GitHubCollector
NewsCollector
WebsiteCollector
SocialCollector
BlogCollector
PressReleaseCollector
```

Все они должны выдавать одинаковый формат `RawDocument`.

---

# 45. Data Pipeline

Основной pipeline:

```text
Collect
   ↓
Deduplicate
   ↓
Clean
   ↓
Normalize
   ↓
Extract Events
   ↓
Generate Embeddings
   ↓
Store
   ↓
Calculate Metrics
   ↓
Calculate Signals
   ↓
Generate Hypotheses
   ↓
Link Evidence
```

Пример:

```python
async def process_document(document):
    cleaned = clean(document)

    events = extract_events(cleaned)

    embedding = embed(cleaned.text)

    await save_events(events)
    await save_embedding(embedding)

    await recalculate_signals(document.company_id)
```

---

# 46. Analytics Engine

Статистику необходимо считать SQL/Python.

Например:

```sql
SELECT
    date_trunc('month', published_at),
    COUNT(*)
FROM events
WHERE
    company_id = :company
    AND event_type = 'job_opening'
GROUP BY 1
ORDER BY 1;
```

Результат:

```text
January     142
February    161
March       197
April       228
```

Далее:

```text
Hiring growth: +60.5%
```

---

# 47. Предлагаемый технологический стек

## Frontend

Варианты:

```text
Next.js
```

или:

```text
Flutter
```

Если требуется единая кодовая база для:

- Web;
    
- Android;
    
- iOS;
    

то Flutter может быть хорошим вариантом.

---

## Backend

```text
Python
FastAPI
```

---

## Database

```text
PostgreSQL
```

---

## Vector Search

```text
pgvector
```

---

## ORM

```text
SQLAlchemy
```

---

## Migrations

```text
Alembic
```

---

## Analytics

```text
Python
SQL
Polars
Pandas
```

---

## Background Processing

На старте:

```text
asyncio
FastAPI Background Tasks
```

Позже:

```text
Redis
Celery
```

---

## AI

```text
Qwen3 1.7B
```

или:

```text
Qwen3 4B
```

---

## Embeddings

```text
Qwen3-Embedding-0.6B
```

---

## Fine-Tuning

```text
LoRA
QLoRA
```

---

## Deployment

```text
Docker
Docker Compose
```

В будущем:

```text
Kubernetes
```

при необходимости.

---

# 48. Структура репозитория

```text
market-intelligence/
│
├── backend/
│   ├── api/
│   │
│   ├── collectors/
│   │
│   ├── parsers/
│   │
│   ├── normalization/
│   │
│   ├── intelligence/
│   │
│   ├── embeddings/
│   │
│   ├── llm/
│   │
│   ├── analytics/
│   │
│   └── workers/
│   │
│   └── main.py
│
├── frontend/
│
├── ml/
│   ├── datasets/
│   ├── evaluation/
│   ├── training/
│   └── notebooks/
│
├── migrations/
│
├── tests/
│
├── scripts/
│
├── docker/
│
├── docker-compose.yml
├── .env.example
└── README.md
```

---

# 49. API

Минимальные endpoints:

```http
GET /companies
```

```http
GET /companies/{id}
```

```http
GET /companies/{id}/events
```

```http
GET /companies/{id}/signals
```

```http
GET /companies/{id}/hypotheses
```

```http
GET /companies/{id}/timeline
```

```http
GET /companies/{id}/technologies
```

```http
GET /companies/{id}/hiring
```

```http
GET /hypotheses/{id}/evidence
```

Позже можно добавить:

```http
POST /search
POST /ai/query
GET /market/trends
GET /market/skills
GET /market/companies
GET /market/salaries
GET /compare/companies
```

---

# 50. Market Dashboard

Пример:

```text
┌──────────────────────────────────────────────┐
│ Job Market Intelligence                     │
├──────────┬──────────┬──────────┬────────────┤
│ 24 580   │ $2 100   │ +12.4%   │ 8 420      │
│ вакансий │ median   │ growth   │ companies  │
├──────────┴──────────┴──────────┴────────────┤
│                                             │
│             Vacancy Dynamics                │
│                    📈                       │
│                                             │
├──────────────────────┬──────────────────────┤
│ Top Skills           │ Top Companies        │
│ Python       35%     │ Google       542     │
│ React        29%     │ Amazon       417     │
│ SQL          26%     │ Microsoft    382     │
└──────────────────────┴──────────────────────┘
```

---

# 51. Companies Page

```text
Search company...

[Google]
[Stripe]
[Cloudflare]
[Revolut]
[Microsoft]
...
```

Можно добавить фильтры:

```text
Industry
Country
Company size
Hiring growth
Technology
```

---

# 52. Company Dashboard

```text
ACME
────────────────────────────────

Hiring       +38%
Engineering  +22%
AI Hiring    +140%
Locations     12

               Hiring
          ╭────────────╮
          │      ╭──── │
          │   ╭──╯     │
          ╰────────────╯

Key Signals

↑ AI hiring             HIGH
↑ Dubai expansion       MEDIUM
↑ Rust adoption         MEDIUM
```

---

# 53. Company Intelligence Screen

```text
What appears to be changing?

1. AI investment ↑

   Confidence: 87%

   Evidence:
   ├── 14 AI vacancies
   ├── AI hiring +130%
   ├── 7 related posts
   └── 2 repositories


2. Middle East expansion

   Confidence: 71%

   Evidence:
   ├── Dubai vacancies +180%
   ├── Regional Sales Manager
   └── localized website
```

---

# 54. AI Chat

В будущем в интерфейсе можно добавить AI Analyst.

Примеры запросов:

```text
Что изменилось в Stripe за последние 3 месяца?
```

```text
Почему система считает, что компания усиливает AI?
```

```text
Какие технологии быстрее всего растут в этой компании?
```

```text
Сравни Cloudflare и Fastly по инженерному найму.
```

```text
Какие компании сейчас активно переходят на Rust?
```

```text
Какие компании могут готовиться к экспансии в Центральную Азию?
```

---

# 55. MVP

Не нужно сразу строить всю платформу.

Первая версия должна отвечать всего на один главный вопрос:

> **Что изменилось в компании X за последние 30–90 дней?**

---

# 56. Ограничение первой версии

Для MVP:

```text
10 компаний

500–2000 вакансий

30–90 дней истории

1 основной источник данных

1 dashboard
```

---

# 57. Первые метрики

На первом этапе достаточно:

```text
hiring_growth
hiring_decline
skill_growth
department_growth
geographic_growth
```

---

# 58. Первые типы сигналов

Например:

```text
AI_HIRING_GROWTH
TECHNOLOGY_GROWTH
DEPARTMENT_GROWTH
GEOGRAPHIC_GROWTH
HIRING_ACCELERATION
HIRING_SLOWDOWN
```

---

# 59. Первые гипотезы

Достаточно трёх:

```text
expansion
technology_shift
strategic_hiring_focus
```

Пример:

```text
HIGH

AI / ML hiring acceleration

Evidence:

→ 38 relevant vacancies
→ previous period: 16
→ current period: 38
→ 7 newly observed ML roles
```

---

# 60. Порядок реализации

Рекомендуемый порядок разработки:

```text
1. Docker Compose
       ↓
2. PostgreSQL + pgvector
       ↓
3. SQLAlchemy models
       ↓
4. Company CRUD
       ↓
5. Documents storage
       ↓
6. Vacancy collector
       ↓
7. Vacancy normalizer
       ↓
8. Event extraction
       ↓
9. Events database
       ↓
10. Basic analytics SQL
       ↓
11. Signals
       ↓
12. Hypothesis rules
       ↓
13. Evidence linking
       ↓
14. REST API
       ↓
15. Company dashboard
       ↓
16. Embeddings
       ↓
17. GitHub collector
       ↓
18. LLM summarization
       ↓
19. Dataset collection
       ↓
20. QLoRA fine-tuning
```

Fine-tuning намеренно находится практически в самом конце.

---

# 61. Первый источник данных

Начать лучше только с:

```text
Vacancies
```

Pipeline:

```text
Vacancy Source
      ↓
Collector
      ↓
Raw Documents
      ↓
Normalization
      ↓
Events
      ↓
Analytics
      ↓
Signals
      ↓
Hypotheses
      ↓
Dashboard
```

---

# 62. Второй источник — GitHub

После стабильной работы вакансий:

```text
Vacancies ─┐
           ├── Events → Signals → Hypotheses
GitHub ────┘
```

GitHub создаёт независимый источник доказательств.

---

# 63. Далее сайты, новости и посты

После GitHub:

```text
Official Websites
Engineering Blogs
Press Releases
News
Public Company Posts
```

При этом архитектура не меняется:

```text
Source
   ↓
Document
   ↓
Event
   ↓
Signal
   ↓
Hypothesis
```

---

# 64. Первый технический milestone

Версия `v0.1` считается готовой, когда можно выполнить условную команду:

```bash
ingest company acme
```

После этого открыть:

```text
localhost:3000/company/acme
```

И увидеть:

```text
Acme
────────────────────────────

742 vacancies analyzed

Hiring            +21%
AI hiring         +63%
Backend hiring     -8%

Top growing skills

1. PyTorch        +72%
2. Kubernetes     +31%
3. Rust           +24%

Detected Signals

HIGH

AI / ML hiring acceleration

Evidence:

→ 38 relevant vacancies
→ growth from 16 → 38
→ 7 newly observed ML roles
```

Если это работает — уже существует настоящий MVP.

---

# 65. Целевая аудитория

## 65.1. Соискатели

Пользователь сможет понимать:

- какие технологии учить;
    
- какие профессии растут;
    
- какие компании активно нанимают;
    
- где появляются возможности;
    
- какие навыки теряют популярность.
    

---

## 65.2. Разработчики

Можно отвечать на вопросы:

> Какие backend-технологии становятся популярнее?

> Какие компании начали использовать Rust?

> Где увеличивается спрос на Flutter?

> Как меняется спрос на Python?

---

## 65.3. Recruiters

Использование:

- отслеживание hiring activity;
    
- emerging roles;
    
- talent market;
    
- новые работодатели;
    
- изменение спроса;
    
- конкурентный найм.
    

---

## 65.4. Компании

Использование:

- competitor intelligence;
    
- talent intelligence;
    
- technology tracking;
    
- benchmarking;
    
- hiring benchmarking;
    
- workforce intelligence.
    

---

## 65.5. Инвесторы и аналитики

Hiring может использоваться как косвенный бизнес-сигнал.

Например:

```text
Sales hiring ↑
+
Engineering hiring ↑
+
New geography
```

может указывать на расширение бизнеса.

---

## 65.6. B2B Sales

Например компания резко начала искать:

```text
Kubernetes
DevOps
SRE
Platform Engineers
```

Это может быть сигналом потенциальной потребности в:

```text
Cloud
Infrastructure
Observability
DevTools
Security
```

---

# 66. Потенциальный Moat

Главная конкурентная ценность проекта со временем будет не в самой LLM.

И не в scraper.

Настоящий moat:

```text
Historical Data
+
Normalized Job Data
+
Company Timelines
+
Event Graph
+
Evidence Graph
+
Signals
+
Historical Behaviour
+
Cross-company Comparisons
+
Human-validated Dataset
```

Если система годами сохраняет изменения компаний, возникает уникальная историческая база данных.

Например можно будет анализировать:

```text
Компания начала активно нанимать ML-инженеров
за 8 месяцев до запуска AI-продукта.
```

Через несколько лет накопится dataset:

```text
signals → real company outcomes
```

И тогда система сможет значительно лучше распознавать ранние изменения.

---

# 67. Чем проект НЕ должен быть

Нельзя превращать систему просто в:

```text
ChatGPT
+
Scraped vacancies
```

где пользователь спрашивает:

> Расскажи мне про компанию.

Такой продукт:

- легко повторить;
    
- сложно проверить;
    
- сложно сделать надёжным;
    
- сложно создать уникальную ценность.
    

Настоящее ядро должно быть:

```text
Data
+
Normalization
+
Historical Storage
+
Time Series
+
Statistics
+
Event Extraction
+
Signal Detection
+
Evidence Graph
+
Hypothesis Engine
+
LLM Interface
```

---

# 68. Конечная архитектура системы

```text
                    DATA SOURCES

       Vacancies       GitHub       News
           │             │            │
       Social        Websites       Blogs
           │             │            │
           └─────────────┼────────────┘
                         │
                         ▼
                  DATA COLLECTORS
                         │
                         ▼
                   RAW DOCUMENTS
                         │
                 ┌───────┴────────┐
                 │                │
                 ▼                ▼
           LLM Extraction     Embeddings
                 │                │
                 └───────┬────────┘
                         │
                         ▼
                       EVENTS
                         │
                         ▼
                 ANALYTICS ENGINE
                         │
                         ▼
                       SIGNALS
                         │
                         ▼
                 HYPOTHESIS ENGINE
                         │
                         ▼
                   EVIDENCE GRAPH
                         │
             ┌───────────┴───────────┐
             │                       │
             ▼                       ▼
     Market Intelligence      Company Intelligence
             │                       │
             └───────────┬───────────┘
                         │
                         ▼
                    AI ANALYST
                         │
                         ▼
                    WEB / MOBILE
```

---

# 69. Архитектура AI-части

```text
                      VACANCY / POST
                            │
                            ▼
                     Normalization
                            │
                            ▼
                     Qwen3 1.7B
                            │
                            ▼
                    Structured JSON
                            │
                ┌───────────┼───────────┐
                │           │           │
                ▼           ▼           ▼
           PostgreSQL   Embeddings   Analytics
                            │
                            ▼
                        pgvector
                │           │
                └─────┬─────┘
                      │
                      ▼
                  FastAPI
                      │
             ┌────────┼────────┐
             ▼        ▼        ▼
         Dashboard  Search   AI Analyst
```

---

# 70. Долгосрочная эволюция проекта

## Stage 1 — Vacancy Analytics

```text
Vacancies
    ↓
Normalization
    ↓
Analytics
    ↓
Dashboard
```

---

## Stage 2 — Company Signals

```text
Vacancies
    ↓
Events
    ↓
Signals
    ↓
Hypotheses
```

---

## Stage 3 — Multi-source Intelligence

```text
Vacancies
GitHub
News
Websites
Public posts
    ↓
Events
    ↓
Signals
    ↓
Evidence Graph
```

---

## Stage 4 — AI Analyst

```text
Evidence Graph
+
Analytics
+
RAG
+
LLM
    ↓
Conversational Analytics
```

---

## Stage 5 — Predictive Intelligence

Когда накопится достаточно исторических данных:

```text
Historical Signals
       +
Known Outcomes
       ↓
Prediction Models
```

Система сможет искать паттерны, которые исторически предшествовали:

- географической экспансии;
    
- запуску новых продуктов;
    
- AI-инвестициям;
    
- росту компании;
    
- замедлению найма;
    
- технологическим миграциям;
    
- созданию новых подразделений.
    

---

# 71. Главное конкурентное преимущество в будущем

Через некоторое время ценность платформы будет состоять не только в текущих данных.

Самой важной станет история:

```text
What changed?
When did it change?
How quickly did it change?
Which signals appeared first?
What happened afterward?
```

Именно эта временная связь позволит строить намного более глубокую аналитику.

---

# 72. Финальная идея проекта

> **Создать AI-powered платформу рыночной и конкурентной аналитики, которая непрерывно анализирует вакансии и другие открытые цифровые следы компаний, строит историю их изменений и автоматически обнаруживает тренды, технологические сдвиги, изменения найма, географическую экспансию и другие ранние бизнес-сигналы с прозрачными доказательствами и оценкой уверенности.**

Главная философия продукта:

> **Не просто показывать данные.**

> **Не просто генерировать AI-summary.**

> **А обнаруживать изменения, связывать слабые сигналы между собой и объяснять пользователю, что, вероятно, происходит и почему система пришла к такому выводу.**
const companyId = Number(window.location.pathname.split("/").filter(Boolean).at(-1));
const api = `/api/v1/companies/${companyId}`;

const element = (id) => document.getElementById(id);

function formatPercent(value) {
  if (value === null || value === undefined) return "Новый";
  return `${value > 0 ? "+" : ""}${Math.round(value)}%`;
}

function dateLabel(value) {
  return new Intl.DateTimeFormat("ru-RU", { month: "short", day: "numeric", year: "numeric" })
    .format(new Date(value));
}

function localizeHypothesisTitle(value) {
  return value
    .replace("AI / ML activity across independent public sources", "Рост AI / ML-активности в независимых источниках")
    .replace("AI / ML activity across hiring and GitHub", "Рост AI / ML-активности в найме и GitHub")
    .replace("AI / ML activity increasing", "Рост AI / ML-активности")
    .replace("Public GitHub delivery activity increasing", "Рост публичной активности поставки в GitHub")
    .replace("First-party public communication activity increasing", "Рост публичной активности компании")
    .replace(/^Public activity growing for (.*) across sources$/, "Рост активности в разных источниках: $1")
    .replace(/^Growing publication focus on /, "Рост фокуса публикаций: ")
    .replace(/^Hiring demand and GitHub activity growing for /, "Рост спроса в найме и GitHub: ")
    .replace(/^Growing GitHub activity in /, "Рост активности GitHub: ")
    .replace("AI / ML hiring acceleration", "Ускорение найма в AI / ML")
    .replace(/^Growing demand for /, "Растущий спрос на ")
    .replace(/^Possible geographic expansion in /, "Возможное расширение: ")
    .replace(/^Hiring focus increasing in /, "Рост фокуса найма: ");
}

function localizeHypothesisDescription(value) {
  if (value.startsWith("The observed hiring pattern suggests")) {
    return "Наблюдаемая динамика найма указывает на рост стратегического внимания к AI/ML. Это гипотеза, а не подтверждённая инициатива компании.";
  }
  if (value.startsWith("The technology mix in published vacancies")) {
    return "Набор технологий в опубликованных вакансиях меняется. Сам по себе спрос в найме не доказывает, что технологическая миграция уже произошла.";
  }
  if (value.startsWith("Vacancy growth in these locations")) {
    return "Рост вакансий в этих локациях может указывать на расширение. Для подтверждения необходим независимый источник.";
  }
  if (value.startsWith("Department-level vacancy growth")) {
    return "Рост вакансий в подразделении указывает на приоритет найма, но сам по себе не подтверждает изменение бизнес-стратегии.";
  }
  if (value.startsWith("The observed public activity suggests")) {
    return "Наблюдаемая публичная активность указывает на рост стратегического внимания к AI/ML. Это гипотеза, а не подтверждённая инициатива компании.";
  }
  if (value.startsWith("The same technologies are growing")) {
    return "Одни и те же технологии растут в вакансиях и публичных GitHub-репозиториях. Независимые доказательства усиливают гипотезу, но не подтверждают технологический переход окончательно.";
  }
  if (value.startsWith("New public repositories show")) {
    return "Новые публичные репозитории показывают рост активности в этих языках. Это сигнал на уровне репозиториев, а не доказательство миграции всей компании.";
  }
  if (value.startsWith("The observed public release or push cadence")) {
    return "Наблюдаемая частота публичных релизов или push-событий может указывать на рост активности поставки. Публичные события GitHub дают лишь частичное подтверждение и не доказывают ускорение всей компании.";
  }
  if (value.startsWith("The same technologies are increasingly visible")) {
    return "Одни и те же технологии всё чаще встречаются в нескольких публичных источниках. Независимые доказательства усиливают гипотезу, но не подтверждают переход всей компании окончательно.";
  }
  if (value.startsWith("These technologies are appearing more often")) {
    return "Эти технологии всё чаще появляются в публичных материалах самой компании. Фокус публикаций сам по себе не доказывает внедрение или миграцию.";
  }
  if (value.startsWith("The company is publishing more frequently")) {
    return "Компания стала чаще публиковать материалы на официальном сайте или в engineering-блоге. Это изменение коммуникации, а не доказательство изменения бизнеса.";
  }
  return value;
}

function localizeFact(value) {
  return value
    .replace(/^Vacancies changed from (\d+) to (\d+)$/, "Количество вакансий: $1 → $2")
    .replace(/^AI-related vacancies changed from (\d+) to (\d+)$/, "AI-вакансии: $1 → $2")
    .replace(/^(.*): (\d+) → (\d+) new public repositories$/, "$1: $2 → $3 новых публичных репозиториев")
    .replace(/^(\d+) → (\d+) new public repositories$/, "$1 → $2 новых публичных репозиториев")
    .replace(/^Public releases: (\d+) → (\d+) public GitHub events$/, "Публичные релизы: $1 → $2")
    .replace(/^Public push activity: (\d+) → (\d+) public GitHub events$/, "Публичные push-события: $1 → $2")
    .replace(/^(.*): (\d+) → (\d+) public publications$/, "$1: $2 → $3 публичных публикаций")
    .replace(/ vacancies$/, " вакансий");
}

function localizeTimelineTitle(item) {
  if (item.kind === "hypothesis") return localizeHypothesisTitle(item.title);
  const signals = {
    "Hiring Acceleration": "Ускорение найма",
    "Hiring Slowdown": "Замедление найма",
    "Ai Hiring Growth": "Рост найма в AI",
    "Technology Growth": "Рост спроса на технологию",
    "Department Growth": "Рост подразделения",
    "Geographic Growth": "Географический рост",
    "Github Repository Growth": "Рост числа GitHub-репозиториев",
    "Github Language Growth": "Рост языка в GitHub",
    "Github Ai Activity": "Рост AI-активности в GitHub",
    "Github Release Growth": "Рост частоты релизов в GitHub",
    "Github Push Activity Growth": "Рост публичной push-активности",
    "Publication Activity Growth": "Рост активности публикаций",
    "Publication Ai Activity": "Рост AI-фокуса публикаций",
    "Publication Technology Growth": "Рост технологии в публикациях",
  };
  if (item.kind === "signal") return signals[item.title] || item.title;
  return item.title
    .replace(/^New vacancy:/, "Новая вакансия:")
    .replace(/^Vacancy closed:/, "Вакансия закрыта:")
    .replace(/^Vacancy reopened:/, "Вакансия открыта повторно:")
    .replace(/^New repository:/, "Новый репозиторий:")
    .replace(/^Repository archived:/, "Репозиторий архивирован:")
    .replace(/^Repository unavailable:/, "Репозиторий недоступен:")
    .replace(/^Repository reappeared:/, "Репозиторий снова доступен:")
    .replace(/^New GitHub release:/, "Новый релиз GitHub:")
    .replace(/^New engineering blog post:/, "Новая публикация engineering-блога:")
    .replace(/^New official publication:/, "Новая официальная публикация:")
    .replace(/^GitHub resource created:/, "Создан ресурс GitHub:");
}

async function getJson(path) {
  const response = await fetch(path, { headers: { Accept: "application/json" } });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(body.detail || `Запрос завершился с кодом ${response.status}`);
  }
  return response.json();
}

function renderChart(series) {
  const target = element("hiring-chart");
  if (!series.length) {
    target.innerHTML = '<div class="empty">В выбранном периоде пока нет вакансий.</div>';
    return;
  }
  const width = 720;
  const height = 250;
  const left = 34;
  const right = 14;
  const top = 15;
  const bottom = 35;
  const max = Math.max(...series.map((point) => point.vacancy_count), 1);
  const x = (index) => left + (index * (width - left - right)) / Math.max(series.length - 1, 1);
  const y = (value) => top + (height - top - bottom) * (1 - value / max);
  const coordinates = series.map((point, index) => `${x(index)},${y(point.vacancy_count)}`);
  const line = coordinates.join(" ");
  const area = `${left},${height - bottom} ${line} ${x(series.length - 1)},${height - bottom}`;
  const grid = [0, 0.5, 1].map((ratio) => {
    const gy = top + ratio * (height - top - bottom);
    const label = Math.round(max * (1 - ratio));
    return `<line class="grid-line" x1="${left}" y1="${gy}" x2="${width - right}" y2="${gy}" />
      <text class="axis-label" x="0" y="${gy + 3}">${label}</text>`;
  }).join("");
  const points = series.map((point, index) =>
    `<circle class="chart-dot" cx="${x(index)}" cy="${y(point.vacancy_count)}" r="4">
      <title>${dateLabel(point.period_start)}: ${point.vacancy_count}</title>
    </circle>
    <text class="axis-label" x="${x(index)}" y="${height - 8}" text-anchor="middle">
      ${new Intl.DateTimeFormat("ru-RU", { month: "short" }).format(new Date(point.period_start))}
    </text>`
  ).join("");
  target.innerHTML = `<svg viewBox="0 0 ${width} ${height}" role="img" aria-label="Вакансии по месяцам">
    <defs><linearGradient id="area-gradient" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0%" stop-color="#78e6af" stop-opacity=".22" />
      <stop offset="100%" stop-color="#78e6af" stop-opacity="0" />
    </linearGradient></defs>
    ${grid}<polygon class="chart-area" points="${area}" />
    <polyline class="chart-line" points="${line}" />${points}</svg>`;
}

function renderTechnologies(trends) {
  const list = element("technologies");
  list.replaceChildren();
  if (!trends.length) {
    list.innerHTML = '<li class="empty">Пока нет наблюдений по технологиям.</li>';
    return;
  }
  trends.slice(0, 7).forEach((item, index) => {
    const row = document.createElement("li");
    const rank = document.createElement("span");
    rank.className = "rank";
    rank.textContent = String(index + 1).padStart(2, "0");
    const skill = document.createElement("span");
    skill.className = "skill";
    skill.textContent = item.skill;
    const trend = document.createElement("span");
    trend.className = `trend${item.change_percent === null ? " new" : ""}`;
    trend.textContent = formatPercent(item.change_percent);
    row.append(rank, skill, trend);
    list.append(row);
  });
}

function renderHypotheses(hypotheses) {
  const target = element("hypotheses");
  target.replaceChildren();
  if (!hypotheses.length) {
    target.innerHTML = '<div class="empty">Ни одна гипотеза пока не достигла порога доказательности.</div>';
    return;
  }
  hypotheses.forEach((item) => {
    const article = document.createElement("article");
    article.className = "hypothesis";
    const head = document.createElement("div");
    head.className = "hypothesis-head";
    const badge = document.createElement("span");
    badge.className = `confidence ${item.confidence_level}`;
    badge.textContent = { high: "высокая", medium: "средняя", low: "низкая" }[item.confidence_level] || item.confidence_level;
    const title = document.createElement("h3");
    title.textContent = localizeHypothesisTitle(item.title);
    const confidence = document.createElement("span");
    confidence.className = "confidence-value";
    confidence.textContent = `${Math.round(item.confidence * 100)}%`;
    head.append(badge, title, confidence);
    const description = document.createElement("p");
    description.textContent = localizeHypothesisDescription(item.description);
    const evidence = document.createElement("div");
    evidence.className = "evidence";
    item.evidence.slice(0, 4).forEach(({ signal }) => {
      const fact = document.createElement("span");
      fact.className = "evidence-item";
      fact.textContent = localizeFact(signal.metadata.fact || signal.signal_type);
      evidence.append(fact);
    });
    article.append(head, description, evidence);
    target.append(article);
  });
}

function renderTimeline(items) {
  const target = element("timeline");
  target.replaceChildren();
  if (!items.length) {
    target.innerHTML = '<div class="empty">События пока не зафиксированы.</div>';
    return;
  }
  items.slice(0, 9).forEach((item) => {
    const row = document.createElement("div");
    row.className = "timeline-item";
    const dot = document.createElement("span");
    dot.className = `timeline-dot ${item.kind}`;
    const body = document.createElement("div");
    const title = document.createElement("div");
    title.className = "timeline-title";
    title.textContent = localizeTimelineTitle(item);
    const date = document.createElement("span");
    date.className = "timeline-date";
    const kind = { fact: "ФАКТ", signal: "СИГНАЛ", hypothesis: "ГИПОТЕЗА" }[item.kind] || item.kind;
    date.textContent = `${kind} · ${dateLabel(item.occurred_at)}`;
    body.append(title, date);
    row.append(dot, body);
    target.append(row);
  });
}

async function loadDashboard() {
  if (!Number.isInteger(companyId) || companyId < 1) {
    throw new Error("В адресе указан некорректный идентификатор компании.");
  }
  element("company-id").textContent = companyId;
  const [company, hiring, technologies, hypotheses, timeline] = await Promise.all([
    getJson(api),
    getJson(`${api}/hiring?days=30`),
    getJson(`${api}/technologies?days=30&limit=12`),
    getJson(`${api}/hypotheses`),
    getJson(`${api}/timeline?days=90`),
  ]);

  document.title = `${company.name} · Serebra`;
  element("company-name").textContent = company.name;
  const companyMeta = [company.industry, company.country, company.domain].filter(Boolean);
  if (company.github_repository_count) {
    companyMeta.push(`${company.github_repository_count} публичных GitHub-репозиториев`);
  }
  if (company.publication_count) {
    companyMeta.push(`${company.publication_count} публикаций компании`);
  }
  element("company-meta").textContent = companyMeta.join(" · ") || "Аналитика публичных данных компании";
  element("open-vacancies").textContent = company.open_vacancy_count.toLocaleString();
  element("vacancy-history").textContent = `${company.vacancy_count.toLocaleString("ru-RU")} вакансий за всю историю`;
  const change = element("hiring-change");
  change.textContent = formatPercent(hiring.change_percent);
  if (hiring.change_percent > 0) change.classList.add("positive");
  if (hiring.change_percent < 0) change.classList.add("negative");
  element("hiring-comparison").textContent = `${hiring.previous_count} → ${hiring.current_count} опубликованных вакансий`;
  element("signal-count").textContent = company.signal_count.toLocaleString();
  element("hypothesis-count").textContent = company.hypothesis_count.toLocaleString();

  renderChart(hiring.series);
  renderTechnologies(technologies);
  renderHypotheses(hypotheses);
  renderTimeline(timeline);
}

loadDashboard().catch((error) => {
  element("company-name").textContent = "Дашборд недоступен";
  const alert = element("error");
  alert.textContent = error.message;
  alert.hidden = false;
});

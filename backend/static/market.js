const element = (id) => document.getElementById(id);

function formatPercent(value) {
  if (value === null || value === undefined) return "Новый";
  return `${value > 0 ? "+" : ""}${Math.round(value)}%`;
}

function formatDate(value) {
  return new Intl.DateTimeFormat("ru-RU", {
    month: "short",
    day: "numeric",
    year: "numeric",
  }).format(new Date(value));
}

function formatAmount(value, currency) {
  const number = Number(value);
  if (!Number.isFinite(number)) return "—";
  return `${new Intl.NumberFormat("ru-RU", { maximumFractionDigits: 0 }).format(number)} ${currency}`;
}

function localizeName(value) {
  const names = {
    "Backend Developer": "Backend-разработчик",
    "Frontend Developer": "Frontend-разработчик",
    "Full Stack Developer": "Fullstack-разработчик",
    "ML Engineer": "ML-инженер",
    "MLOps Engineer": "MLOps-инженер",
    "Data Scientist": "Data Scientist",
    "Data Engineer": "Data-инженер",
    "Security Engineer": "Инженер по безопасности",
    "Site Reliability Engineer": "SRE-инженер",
    "Platform Engineer": "Платформенный инженер",
    "Product Manager": "Продакт-менеджер",
    "Kyrgyzstan": "Кыргызстан",
    "United States": "США",
    "United Arab Emirates": "ОАЭ",
    "Remote": "Удалённо",
    "Office": "Офис",
    "Hybrid": "Гибрид",
    "Unknown": "Не указано",
  };
  return names[value] || value;
}

async function getJson(path) {
  const response = await fetch(path, { headers: { Accept: "application/json" } });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(body.detail || `Запрос завершился с кодом ${response.status}`);
  }
  return response.json();
}

function empty(target, message) {
  const block = document.createElement("div");
  block.className = "empty compact-empty";
  block.textContent = message;
  target.replaceChildren(block);
}

function renderTrends(targetId, trends) {
  const target = element(targetId);
  target.replaceChildren();
  if (!trends.length) {
    empty(target, "В этом периоде пока нет наблюдений.");
    return;
  }
  trends.slice(0, 8).forEach((item, index) => {
    const row = document.createElement("li");
    const rank = document.createElement("span");
    rank.className = "rank";
    rank.textContent = String(index + 1).padStart(2, "0");
    const name = document.createElement("span");
    name.className = "skill";
    name.textContent = localizeName(item.name);
    const count = document.createElement("span");
    count.className = "market-count";
    count.textContent = item.current_count.toLocaleString();
    const trend = document.createElement("span");
    trend.className = `trend${item.change_percent === null ? " new" : ""}`;
    trend.textContent = formatPercent(item.change_percent);
    row.append(rank, name, count, trend);
    target.append(row);
  });
}

function renderDistribution(values) {
  const target = element("remote-types");
  target.replaceChildren();
  const entries = Object.entries(values).sort((a, b) => b[1] - a[1]);
  if (!entries.length) {
    empty(target, "В этом периоде нет данных о формате работы.");
    return;
  }
  const total = entries.reduce((sum, [, count]) => sum + count, 0);
  entries.forEach(([name, count]) => {
    const row = document.createElement("div");
    row.className = "distribution-row";
    const label = document.createElement("div");
    label.className = "distribution-label";
    const title = document.createElement("span");
    title.textContent = localizeName(name);
    const value = document.createElement("span");
    value.textContent = `${count} · ${Math.round((count / total) * 100)}%`;
    label.append(title, value);
    const track = document.createElement("div");
    track.className = "distribution-track";
    const fill = document.createElement("i");
    fill.style.width = `${(count / total) * 100}%`;
    track.append(fill);
    row.append(label, track);
    target.append(row);
  });
}

function createSalaryCard(item, normalized = false) {
  const card = document.createElement("article");
  card.className = `salary-card${normalized ? " normalized" : ""}`;
  const head = document.createElement("div");
  head.className = "salary-head";
  const currency = document.createElement("span");
  currency.className = "currency-badge";
  currency.textContent = normalized ? `Сводно · ${item.currency}` : item.currency;
  const samples = document.createElement("span");
  samples.className = "salary-sample";
  samples.textContent = `${item.sample_count} образцов`;
  head.append(currency, samples);
  const median = document.createElement("strong");
  median.textContent = formatAmount(item.median, item.currency);
  const caption = document.createElement("small");
  caption.textContent = normalized
    ? "медиана после пересчёта по сохранённым курсам"
    : "медиана опубликованного диапазона";
  const range = document.createElement("div");
  range.className = "salary-range";
  range.textContent = `${formatAmount(item.percentile_25, item.currency)} — ${formatAmount(item.percentile_75, item.currency)} · средние 50%`;
  const roles = document.createElement("div");
  roles.className = "salary-roles";
  item.roles.slice(0, 4).forEach((role) => {
    const row = document.createElement("div");
    const name = document.createElement("span");
    name.textContent = localizeName(role.name);
    const value = document.createElement("span");
    value.textContent = formatAmount(role.median, item.currency);
    row.append(name, value);
    roles.append(row);
  });
  card.append(head, median, caption, range, roles);
  return card;
}

function renderSalaries(data) {
  const target = element("salaries");
  target.replaceChildren();
  if (!data.currencies.length) {
    empty(target, "В этом периоде нет вакансий с опубликованной зарплатой.");
    return;
  }
  if (data.normalized) {
    target.append(createSalaryCard(data.normalized, true));
    const rateCount = data.exchange_rates?.length || 0;
    element("salary-mode").textContent = `Пересчёт в ${data.target_currency} · ${rateCount} курсов`;
  }
  data.currencies.forEach((item) => {
    target.append(createSalaryCard(item));
  });
  if (data.excluded_currencies?.length) {
    const warning = document.createElement("p");
    warning.className = "salary-warning";
    warning.textContent = `Нет подходящего курса для: ${data.excluded_currencies.join(", ")}`;
    target.append(warning);
  }
}

function renderCollectorRuns(runs) {
  const target = element("collector-runs");
  target.replaceChildren();
  if (!runs.length) {
    empty(target, "Запуски сборщиков пока не зафиксированы.");
    return;
  }
  runs.forEach((item) => {
    const row = document.createElement("div");
    row.className = "collector-row";
    const identity = document.createElement("div");
    const name = document.createElement("strong");
    name.textContent = item.collector;
    const trigger = document.createElement("small");
    trigger.textContent = `${item.triggered_by} · #${item.id}`;
    identity.append(name, trigger);
    const status = document.createElement("span");
    status.className = `run-status ${item.status}`;
    status.textContent = {
      succeeded: "успешно",
      failed: "ошибка",
      running: "выполняется",
    }[item.status] || item.status;
    const metrics = document.createElement("span");
    metrics.className = "run-metrics";
    if (item.status === "failed") {
      metrics.textContent = item.error_message || "Неизвестная ошибка сборщика";
    } else {
      const imported = item.metrics.imported ?? 0;
      const received = item.metrics.received ?? item.metrics.vacancies_found ?? 0;
      metrics.textContent = `${imported} импортировано · ${received} обнаружено`;
    }
    const timing = document.createElement("span");
    timing.className = "run-timing";
    const duration = item.duration_ms === null ? "выполняется" : `${item.duration_ms} мс`;
    timing.textContent = `${formatDate(item.started_at)} · ${duration}`;
    row.append(identity, status, metrics, timing);
    target.append(row);
  });
}

async function loadDashboard() {
  const [summary, salaries, runs] = await Promise.all([
    getJson("/api/v1/market/summary?days=30&limit=10"),
    getJson("/api/v1/market/salaries?days=90&limit=6&target_currency=KGS"),
    getJson("/api/v1/collector-runs?limit=8"),
  ]);
  element("period-label").textContent = `${formatDate(summary.period_start)} — ${formatDate(summary.period_end)} · последний наблюдаемый период`;
  element("active-vacancies").textContent = summary.active_vacancies.toLocaleString();
  const marketChange = element("market-change");
  marketChange.textContent = formatPercent(summary.change_percent);
  if (summary.change_percent > 0) marketChange.classList.add("positive");
  if (summary.change_percent < 0) marketChange.classList.add("negative");
  element("market-comparison").textContent = `${summary.previous_count} → ${summary.current_count} опубликованных вакансий`;
  element("companies-count").textContent = summary.companies.toLocaleString();
  element("salary-coverage").textContent = `${Math.round(salaries.coverage_percent)}%`;
  element("salary-samples").textContent = `${salaries.vacancies_with_salary} из ${salaries.vacancies_in_period} вакансий`;
  renderTrends("roles", summary.roles);
  renderTrends("skills", summary.skills);
  renderTrends("hiring-companies", summary.companies_by_hiring);
  renderTrends("countries", summary.countries);
  renderDistribution(summary.remote_types);
  renderSalaries(salaries);
  renderCollectorRuns(runs);
}

loadDashboard().catch((error) => {
  const alert = element("error");
  alert.textContent = error.message;
  alert.hidden = false;
});

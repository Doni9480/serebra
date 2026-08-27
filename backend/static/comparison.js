const element = (id) => document.getElementById(id);

function formatPercent(value) {
  if (value === null || value === undefined) return "Новый";
  return `${value > 0 ? "+" : ""}${Math.round(value)}%`;
}

function formatDate(value) {
  return new Intl.DateTimeFormat("ru-RU", {
    day: "numeric",
    month: "short",
    year: "numeric",
  }).format(new Date(value));
}

function localizeInsight(value) {
  return value
    .replace("Public GitHub delivery activity increasing", "Рост публичной активности поставки в GitHub")
    .replace("AI / ML activity across hiring and GitHub", "Рост AI / ML-активности в найме и GitHub")
    .replace("AI / ML activity increasing", "Рост AI / ML-активности")
    .replace(/^Hiring demand and GitHub activity growing for /, "Рост спроса в найме и GitHub: ")
    .replace(/^Growing GitHub activity in /, "Рост активности GitHub: ")
    .replace(/^Growing demand for /, "Растущий спрос на ")
    .replace(/^Possible geographic expansion in /, "Возможное расширение: ")
    .replace(/^Hiring focus increasing in /, "Рост фокуса найма: ")
    .replace(/^Vacancies changed from (\d+) to (\d+)$/, "Количество вакансий: $1 → $2")
    .replace(/^(.*): (\d+) → (\d+) new public repositories$/, "$1: $2 → $3 новых публичных репозиториев")
    .replace(/^Public releases: (\d+) → (\d+) public GitHub events$/, "Публичные релизы: $1 → $2")
    .replace(/^Public push activity: (\d+) → (\d+) public GitHub events$/, "Публичные push-события: $1 → $2");
}

async function getJson(path) {
  const response = await fetch(path, { headers: { Accept: "application/json" } });
  if (!response.ok) {
    const body = await response.json().catch(() => ({}));
    throw new Error(body.detail || `Запрос завершился с кодом ${response.status}`);
  }
  return response.json();
}

function metric(label, value) {
  const block = document.createElement("div");
  block.className = "comparison-metric";
  const title = document.createElement("span");
  title.textContent = label;
  const change = document.createElement("strong");
  change.textContent = formatPercent(value.change_percent);
  if (value.change_percent > 0) change.className = "positive";
  if (value.change_percent < 0) change.className = "negative";
  const counts = document.createElement("small");
  counts.textContent = `${value.previous_count} → ${value.current_count}`;
  block.append(title, change, counts);
  return block;
}

function insightBlock(label, insight) {
  const section = document.createElement("div");
  section.className = "insight";
  const title = document.createElement("span");
  title.textContent = insight ? localizeInsight(insight.title) : "Недостаточно наблюдений";
  const meta = document.createElement("small");
  meta.textContent = insight
    ? `${label} · уверенность ${Math.round(insight.confidence * 100)}%`
    : label;
  section.append(title, meta);
  return section;
}

function companyCard(company) {
  const card = document.createElement("article");
  card.className = "company-comparison";
  const head = document.createElement("header");
  head.className = "comparison-company-head";
  const identity = document.createElement("div");
  const name = document.createElement("h2");
  name.textContent = company.name;
  const meta = document.createElement("p");
  meta.textContent = [company.industry, company.country, company.domain].filter(Boolean).join(" · ") || "Публичный профиль";
  identity.append(name, meta);
  const profile = document.createElement("a");
  profile.className = "profile-link";
  profile.href = `/company/${company.company_id}`;
  profile.textContent = "Профиль →";
  head.append(identity, profile);

  const metrics = document.createElement("div");
  metrics.className = "comparison-metrics";
  metrics.append(
    metric("Найм", company.hiring),
    metric("Новые репозитории", company.github_repositories),
    metric("Публичные релизы", company.github_releases),
    metric("Push-активность", company.github_push_activity),
    metric("AI / ML-активность", company.ai_activity),
  );

  const technologies = document.createElement("section");
  technologies.className = "comparison-section";
  const technologiesTitle = document.createElement("h3");
  technologiesTitle.textContent = "Технологии: вакансии + новые репозитории";
  technologies.append(technologiesTitle);
  if (!company.technologies.length) {
    const empty = document.createElement("p");
    empty.className = "hero-meta";
    empty.textContent = "Нет технологических наблюдений в выбранном периоде.";
    technologies.append(empty);
  }
  company.technologies.forEach((item) => {
    const row = document.createElement("div");
    row.className = "technology-row";
    const techName = document.createElement("span");
    techName.textContent = item.name;
    const sources = document.createElement("small");
    sources.textContent = `${item.current_vacancies} вакансий · ${item.current_repositories} реп.`;
    const trend = document.createElement("span");
    trend.className = `trend${item.change_percent === null ? " new" : ""}`;
    trend.textContent = formatPercent(item.change_percent);
    row.append(techName, sources, trend);
    technologies.append(row);
  });

  const insights = document.createElement("section");
  insights.className = "comparison-section";
  const insightsTitle = document.createElement("h3");
  insightsTitle.textContent = "Главные выводы";
  insights.append(
    insightsTitle,
    insightBlock("Сильнейший сигнал", company.strongest_signal),
    insightBlock("Сильнейшая гипотеза", company.strongest_hypothesis),
  );
  card.append(head, metrics, technologies, insights);
  return card;
}

async function runComparison() {
  const first = Number(element("company-a").value);
  const second = Number(element("company-b").value);
  const days = Number(element("days").value);
  if (!first || !second || first === second) throw new Error("Выберите две разные компании.");
  const query = new URLSearchParams({ days: String(days) });
  query.append("company_ids", String(first));
  query.append("company_ids", String(second));
  const data = await getJson(`/api/v1/compare/companies?${query}`);
  element("comparison").replaceChildren(...data.companies.map(companyCard));
  element("period-label").textContent = `${formatDate(data.period_start)} — ${formatDate(data.period_end)} · сравнение с предыдущими ${data.days} днями`;
  element("error").hidden = true;
  window.history.replaceState(null, "", `/compare?ids=${first},${second}&days=${days}`);
}

function showError(error) {
  const alert = element("error");
  alert.textContent = error.message;
  alert.hidden = false;
}

async function initialize() {
  const companies = await getJson("/api/v1/companies?limit=200");
  if (companies.length < 2) throw new Error("Для сравнения нужны как минимум две компании.");
  const params = new URLSearchParams(window.location.search);
  const selectedIds = (params.get("ids") || "").split(",").map(Number);
  const fallbackIds = companies.slice(0, 2).map((item) => item.id);
  const [first, second] = selectedIds.length === 2 && selectedIds.every(Number.isInteger)
    ? selectedIds
    : fallbackIds;
  for (const select of [element("company-a"), element("company-b")]) {
    companies.forEach((company) => {
      const option = document.createElement("option");
      option.value = company.id;
      option.textContent = company.name;
      select.append(option);
    });
  }
  element("company-a").value = first;
  element("company-b").value = second;
  if (params.has("days")) element("days").value = params.get("days");
  await runComparison();
}

element("compare-button").addEventListener("click", () => runComparison().catch(showError));
initialize().catch(showError);

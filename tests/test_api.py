from datetime import UTC, datetime, timedelta
from decimal import Decimal

from sqlalchemy import select

from backend.api.routes import companies as company_routes
from backend.collectors.greenhouse import CollectedVacancies
from backend.db.models import Document, Event, Vacancy
from backend.schemas.vacancy import SourceInput, VacancyInput


def _vacancy(
    number: int,
    published_at: datetime,
    *,
    title: str = "Backend Engineer",
    description: str = "Python, PostgreSQL and Docker",
    country: str = "United States",
) -> dict:
    return {
        "external_id": f"job-{number}",
        "title": title,
        "description": description,
        "url": f"https://jobs.example.test/{number}",
        "location": f"{country} office",
        "country": country,
        "published_at": published_at.isoformat(),
    }


def test_company_vacancy_intelligence_flow(client, db_session):
    company_response = client.post(
        "/api/v1/companies",
        json={
            "name": "Acme",
            "domain": "acme.example",
            "industry": "Technology",
            "country": "United States",
        },
    )
    assert company_response.status_code == 201
    company_id = company_response.json()["id"]

    period_end = datetime(2026, 3, 31, 12, tzinfo=UTC)
    previous = [_vacancy(index, period_end - timedelta(days=45 - index)) for index in range(1, 5)]
    previous[0]["title"] = "Machine Learning Engineer"
    previous[0]["description"] = "Python and PyTorch"
    current = [
        _vacancy(10 + index, period_end - timedelta(days=offset))
        for index, offset in enumerate((20, 16, 12, 8, 4, 0), start=1)
    ]
    for item in current[:4]:
        item.update(
            title="Senior Machine Learning Engineer",
            description="Build inference systems with Python, PyTorch, CUDA and Kubernetes",
            country="United Arab Emirates",
            location="Dubai",
        )

    import_response = client.post(
        f"/api/v1/companies/{company_id}/vacancies/import",
        json={
            "source": {
                "platform": "Acme Careers",
                "url": "https://acme.example/careers",
            },
            "vacancies": previous + current,
            "recalculate_days": 30,
        },
    )
    assert import_response.status_code == 201, import_response.text
    import_result = import_response.json()
    assert import_result["received"] == 10
    assert import_result["imported"] == 10
    assert import_result["events_created"] == 10
    assert import_result["signals_created"] >= 4
    assert import_result["hypotheses_created"] >= 2

    raw_document = db_session.scalar(select(Document).where(Document.external_id == "job-11"))
    normalized_vacancy = db_session.scalar(
        select(Vacancy).where(Vacancy.document_id == raw_document.id)
    )
    assert raw_document.raw_text.startswith("Build inference systems")
    assert len(raw_document.content_hash) == 64
    assert normalized_vacancy.normalized_title == "ML Engineer"
    assert {"CUDA", "PyTorch", "Kubernetes"}.issubset(normalized_vacancy.skills)

    signals = client.get(f"/api/v1/companies/{company_id}/signals").json()
    signal_types = {signal["signal_type"] for signal in signals}
    assert "AI_HIRING_GROWTH" in signal_types
    assert "GEOGRAPHIC_GROWTH" in signal_types
    assert all("fact" in signal["metadata"] for signal in signals)
    assert all(signal["metadata"]["source_urls"] for signal in signals)

    hypotheses = client.get(f"/api/v1/companies/{company_id}/hypotheses").json()
    ai_hypothesis = next(item for item in hypotheses if "AI / ML" in item["title"])
    assert ai_hypothesis["type"] == "strategic_hiring_focus"
    assert ai_hypothesis["evidence"]
    assert "hypothesis" in ai_hypothesis["description"].lower()

    evidence_response = client.get(f"/api/v1/hypotheses/{ai_hypothesis['id']}/evidence")
    assert evidence_response.status_code == 200
    assert evidence_response.json()[0]["signal"]["signal_type"] == "AI_HIRING_GROWTH"

    hiring = client.get(f"/api/v1/companies/{company_id}/hiring?days=30").json()
    assert hiring["current_count"] == 6
    assert hiring["previous_count"] == 4
    assert hiring["change_percent"] == 50.0

    timeline = client.get(f"/api/v1/companies/{company_id}/timeline").json()
    assert {item["kind"] for item in timeline} == {"fact", "signal", "hypothesis"}

    company = client.get(f"/api/v1/companies/{company_id}").json()
    assert company["vacancy_count"] == 10
    assert company["open_vacancy_count"] == 10
    assert company["closed_vacancy_count"] == 0
    assert company["signal_count"] == import_result["signals_created"]

    duplicate_response = client.post(
        f"/api/v1/companies/{company_id}/vacancies/import",
        json={
            "source": {
                "platform": "Acme Careers",
                "url": "https://acme.example/careers",
            },
            "vacancies": previous + current,
            "recalculate_days": 30,
        },
    )
    assert duplicate_response.status_code == 201
    assert duplicate_response.json()["imported"] == 0
    assert duplicate_response.json()["duplicates"] == 10


def test_company_uniqueness_is_reported_as_conflict(client):
    payload = {"name": "Unique Co", "domain": "unique.example"}
    assert client.post("/api/v1/companies", json=payload).status_code == 201
    response = client.post("/api/v1/companies", json=payload)
    assert response.status_code == 409


def test_greenhouse_snapshots_close_and_reopen_vacancies(client, db_session, monkeypatch):
    company_id = client.post(
        "/api/v1/companies", json={"name": "Snapshot Co", "domain": "snapshot.example"}
    ).json()["id"]
    observed_at = datetime(2026, 8, 25, 10, tzinfo=UTC)
    source = SourceInput(
        platform="Greenhouse",
        url="https://boards-api.greenhouse.io/v1/boards/snapshot/jobs",
    )
    jobs = [
        VacancyInput.model_validate(
            _vacancy(index, observed_at - timedelta(days=index), title=f"Engineer {index}")
        )
        for index in (1, 2)
    ]
    snapshots = [
        CollectedVacancies(source=source, vacancies=jobs, collected_at=observed_at),
        CollectedVacancies(
            source=source,
            vacancies=jobs[1:],
            collected_at=observed_at + timedelta(days=1),
        ),
        CollectedVacancies(
            source=source,
            vacancies=jobs,
            collected_at=observed_at + timedelta(days=2),
        ),
    ]

    async def fake_collector(*_args, **_kwargs):
        return snapshots.pop(0)

    monkeypatch.setattr(company_routes, "collect_greenhouse", fake_collector)
    endpoint = f"/api/v1/companies/{company_id}/vacancies/collect/greenhouse"

    first = client.post(endpoint, json={"board_token": "snapshot"})
    assert first.status_code == 200, first.text
    assert first.json()["imported"] == 2
    assert first.json()["closed"] == 0

    second = client.post(endpoint, json={"board_token": "snapshot"})
    assert second.status_code == 200
    assert second.json()["duplicates"] == 1
    assert second.json()["closed"] == 1
    closed_response = client.get(f"/api/v1/companies/{company_id}/vacancies?status=closed")
    assert closed_response.status_code == 200
    assert [item["title"] for item in closed_response.json()] == ["Engineer 1"]
    closed = db_session.scalar(select(Vacancy).where(Vacancy.title == "Engineer 1"))
    assert closed.status == "closed"
    assert closed.closed_at.replace(tzinfo=UTC) == observed_at + timedelta(days=1)

    third = client.post(endpoint, json={"board_token": "snapshot"})
    assert third.status_code == 200
    assert third.json()["reopened"] == 1
    db_session.refresh(closed)
    assert closed.status == "active"
    assert closed.closed_at is None
    assert closed.last_seen_at.replace(tzinfo=UTC) == observed_at + timedelta(days=2)

    event_types = set(db_session.scalars(select(Event.event_type)))
    assert {"job_opening", "job_closing", "job_reopening"}.issubset(event_types)
    summary = client.get(f"/api/v1/companies/{company_id}").json()
    assert summary["open_vacancy_count"] == 2
    assert summary["closed_vacancy_count"] == 0


def test_company_dashboard_is_served(client):
    response = client.get("/company/42")
    assert response.status_code == 200
    assert "Аналитика компании" in response.text
    assert "/static/dashboard.js" in response.text


def test_market_dashboard_is_served(client):
    response = client.get("/market")
    assert response.status_code == 200
    assert "Аналитика рынка вакансий" in response.text
    assert "/static/market.js" in response.text


def test_market_summary_compares_the_latest_equal_periods(client):
    anchor = datetime(2026, 8, 27, 12, tzinfo=UTC)
    companies = []
    for name in ("Alpha", "Beta"):
        companies.append(client.post("/api/v1/companies", json={"name": name}).json()["id"])

    alpha_vacancies = [
        _vacancy(index, anchor - timedelta(days=days), title="Python Backend Engineer")
        for index, days in enumerate((12, 10, 6, 3, 0), start=100)
    ]
    beta_vacancies = [
        _vacancy(index, anchor - timedelta(days=days), title="QA Engineer")
        for index, days in enumerate((11, 2), start=200)
    ]
    for vacancy, salary in zip(
        alpha_vacancies,
        (100000, 120000, 200000, 220000, 300000),
        strict=True,
    ):
        vacancy.update(salary_from=salary, salary_to=salary, currency="KGS")
    for vacancy, salary in zip(beta_vacancies, (900, 1000), strict=True):
        vacancy.update(salary_from=salary, salary_to=salary, currency="USD")
    for company_id, vacancies in zip(companies, (alpha_vacancies, beta_vacancies), strict=True):
        response = client.post(
            f"/api/v1/companies/{company_id}/vacancies/import",
            json={
                "source": {"platform": "Careers", "url": f"https://{company_id}.test/jobs"},
                "vacancies": vacancies,
                "recalculate_days": 7,
            },
        )
        assert response.status_code == 201, response.text

    response = client.get("/api/v1/market/summary?days=7&limit=5")
    assert response.status_code == 200, response.text
    summary = response.json()
    assert summary["current_count"] == 4
    assert summary["previous_count"] == 3
    assert summary["change_percent"] == 33.33
    assert summary["active_vacancies"] == 7
    assert summary["companies"] == 2
    assert summary["companies_by_hiring"][0] == {
        "name": "Alpha",
        "current_count": 3,
        "previous_count": 2,
        "change_percent": 50.0,
    }
    assert summary["roles"][0]["name"] == "Backend Developer"

    salaries = client.get("/api/v1/market/salaries?days=7&limit=5")
    assert salaries.status_code == 200, salaries.text
    salary_data = salaries.json()
    assert salary_data["vacancies_in_period"] == 4
    assert salary_data["vacancies_with_salary"] == 4
    assert salary_data["coverage_percent"] == 100.0
    by_currency = {item["currency"]: item for item in salary_data["currencies"]}
    assert by_currency["KGS"]["sample_count"] == 3
    assert Decimal(str(by_currency["KGS"]["median"])) == Decimal("220000.00")
    assert by_currency["USD"]["sample_count"] == 1

    rate_payload = {
        "base_currency": "usd",
        "quote_currency": "kgs",
        "rate": "87.5",
        "effective_at": (anchor - timedelta(days=1)).isoformat(),
        "source": "NBKR test fixture",
        "source_url": "https://example.test/rates",
    }
    rate_response = client.post("/api/v1/exchange-rates", json=rate_payload)
    assert rate_response.status_code == 201, rate_response.text
    assert rate_response.json()["base_currency"] == "USD"
    assert rate_response.json()["quote_currency"] == "KGS"

    duplicate_rate = client.post("/api/v1/exchange-rates", json=rate_payload)
    assert duplicate_rate.status_code == 409

    rates = client.get("/api/v1/exchange-rates?base_currency=usd&quote_currency=kgs")
    assert rates.status_code == 200
    assert [item["source"] for item in rates.json()] == ["NBKR test fixture"]

    future_rate = client.post(
        "/api/v1/exchange-rates",
        json={
            **rate_payload,
            "rate": "999",
            "effective_at": (anchor + timedelta(days=1)).isoformat(),
            "source": "Future test fixture",
        },
    )
    assert future_rate.status_code == 201, future_rate.text

    normalized = client.get("/api/v1/market/salaries?days=7&limit=5&target_currency=kgs")
    assert normalized.status_code == 200, normalized.text
    normalized_data = normalized.json()
    assert normalized_data["target_currency"] == "KGS"
    assert normalized_data["normalized_sample_count"] == 4
    assert normalized_data["normalized_coverage_percent"] == 100.0
    assert normalized_data["excluded_currencies"] == []
    assert normalized_data["normalized"]["currency"] == "KGS"
    assert Decimal(str(normalized_data["normalized"]["median"])) == Decimal("210000.00")
    assert normalized_data["exchange_rates"][0]["source"] == "NBKR test fixture"
    assert Decimal(str(normalized_data["exchange_rates"][0]["rate"])) == Decimal("87.5")
    assert normalized_data["exchange_rates"][0]["inverse"] is False

    normalized_usd = client.get("/api/v1/market/salaries?days=7&limit=5&target_currency=USD")
    assert normalized_usd.status_code == 200, normalized_usd.text
    usd_data = normalized_usd.json()
    assert usd_data["normalized_sample_count"] == 4
    assert Decimal(str(usd_data["normalized"]["median"])) == Decimal("2400.00")
    assert usd_data["exchange_rates"][0]["source"] == "NBKR test fixture"
    assert usd_data["exchange_rates"][0]["inverse"] is True

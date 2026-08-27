import asyncio
from datetime import UTC, datetime

import httpx
from sqlalchemy import func, select

from backend.api.routes import market as market_routes
from backend.collectors.devkg import (
    CollectedDevKGVacancies,
    DevKGVacancy,
    collect_devkg,
    parse_devkg_details,
    parse_devkg_vacancy,
    parse_telegram_preview,
)
from backend.collectors.greenhouse import CollectorError
from backend.db.models import Company, Document, Vacancy
from backend.schemas.vacancy import SourceInput, VacancyInput
from backend.services.market_ingestion import import_devkg_market_snapshot


def _message_html(
    message_id: int,
    published_at: str,
    heading: str,
    salary: str,
    job_id: str,
    *,
    job_type: str = "Работа в офисе",
    tags: str = "#company #office #monthly #bishkek",
) -> str:
    return f"""
    <div class="tgme_widget_message_wrap js-widget_message_wrap">
      <div class="tgme_widget_message js-widget_message" data-post="findwork/{message_id}">
        <div class="tgme_widget_message_bubble">
          <div class="tgme_widget_message_text js-message_text">
            {heading}<br>{job_type}<br>{salary}<br>Тэги: {tags}<br>
            Требования, контакты и условия тут:<br>
            <a href="https://devkg.com/tg/{job_id}">https://devkg.com/tg/{job_id}</a>
          </div>
          <a class="tgme_widget_message_date" href="https://t.me/findwork/{message_id}">
            <time datetime="{published_at}">10:00</time>
          </a>
        </div>
      </div>
    </div>
    """


def test_devkg_parser_extracts_company_salary_location_and_permalink():
    html = _message_html(
        58899,
        "2026-08-26T10:00:00+00:00",
        "MMARKET: Senior Python developer",
        "От 250000 KGS в месяц",
        "j-22685",
    )
    messages = parse_telegram_preview(html)
    assert len(messages) == 1

    result = parse_devkg_vacancy(messages[0])
    assert result is not None
    assert result.company_name == "MMARKET"
    assert result.vacancy.external_id == "j-22685"
    assert result.vacancy.title == "Senior Python developer"
    assert result.vacancy.salary_from == 250000
    assert result.vacancy.salary_to is None
    assert result.vacancy.currency == "KGS"
    assert result.vacancy.location == "Bishkek"
    assert result.vacancy.country == "Kyrgyzstan"
    assert result.vacancy.remote_type == "Office"
    assert result.vacancy.url == "https://t.me/findwork/58899"


def test_devkg_collector_deduplicates_reposts_and_keeps_latest_message():
    html = _message_html(
        100,
        "2026-08-25T10:00:00+00:00",
        'ОАО "Тундук": DevOps инженер',
        "От 160000 KGS в месяц",
        "j-22607",
    ) + _message_html(
        101,
        "2026-08-26T10:00:00+00:00",
        'ОАО "Тундук": DevOps инженер',
        "От 160000 KGS в месяц",
        "j-22607",
    )

    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text=html)

    async def collect():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await collect_devkg(client=client)

    snapshot = asyncio.run(collect())
    assert snapshot.messages_scanned == 2
    assert len(snapshot.vacancies) == 1
    assert snapshot.vacancies[0].vacancy.url == "https://t.me/findwork/101"


def test_devkg_history_cursor_resumes_without_skipping_messages():
    pages = {
        "200": _message_html(
            199,
            "2026-08-25T10:00:00+00:00",
            "Alpha: Backend Engineer",
            "От 100000 KGS в месяц",
            "j-199",
        )
        + _message_html(
            198,
            "2026-08-24T10:00:00+00:00",
            "Beta: QA Engineer",
            "От 90000 KGS в месяц",
            "j-198",
        ),
        "199": _message_html(
            198,
            "2026-08-24T10:00:00+00:00",
            "Beta: QA Engineer",
            "От 90000 KGS в месяц",
            "j-198",
        ),
        "198": "",
    }

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, text=pages[request.url.params["before"]])

    async def collect(before: int):
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await collect_devkg(
                pages=1,
                limit=1,
                include_details=False,
                before_message_id=before,
                client=client,
            )

    first = asyncio.run(collect(200))
    assert [item.vacancy.external_id for item in first.vacancies] == ["j-199"]
    assert first.next_before_message_id == 199
    assert first.reached_history_end is False

    second = asyncio.run(collect(first.next_before_message_id))
    assert [item.vacancy.external_id for item in second.vacancies] == ["j-198"]
    assert second.next_before_message_id == 198

    exhausted = asyncio.run(collect(second.next_before_message_id))
    assert exhausted.vacancies == []
    assert exhausted.next_before_message_id == 198
    assert exhausted.reached_history_end is True


def test_devkg_details_use_standard_job_posting_json_ld():
    html = """
    <script type="application/ld+json">
    {
      "@context": "https://schema.org",
      "@type": "JobPosting",
      "title": "DevOps Engineer",
      "datePosted": "2026-08-02T03:53:48.936Z",
      "description": "<p>Build infrastructure with Docker.</p><p>Use Kubernetes.</p>",
      "employmentType": "FULL_TIME",
      "hiringOrganization": {"@type": "Organization", "name": "Acme KG"},
      "baseSalary": {
        "@type": "MonetaryAmount",
        "currency": "KGS",
        "value": {"minValue": 120000, "maxValue": 180000}
      },
      "jobLocation": {"@type": "Place", "address": "Bishkek"}
    }
    </script>
    """
    details = parse_devkg_details(html)
    assert details is not None
    assert details.company_name == "Acme KG"
    assert details.description == "Build infrastructure with Docker.\nUse Kubernetes."
    assert details.salary_from == 120000
    assert details.salary_to == 180000
    assert details.currency == "KGS"
    assert details.country == "Kyrgyzstan"
    assert details.employment_type == "Full-time"
    assert details.published_at == datetime(2026, 8, 2, 3, 53, 48, 936000, tzinfo=UTC)


def test_devkg_collector_enriches_feed_post_with_full_card():
    telegram_html = _message_html(
        58899,
        "2026-08-26T10:00:00+00:00",
        "Acme KG: DevOps Engineer",
        "От 120000 KGS в месяц",
        "j-22685",
    )
    detail_html = """
    <script type="application/ld+json">
    {
      "@type": "JobPosting",
      "title": "Senior DevOps Engineer",
      "datePosted": "2026-08-20T10:00:00Z",
      "description": "<p>Docker, Kubernetes and Terraform.</p>",
      "hiringOrganization": {"name": "ACME KG"},
      "jobLocation": {"address": "Bishkek"}
    }
    </script>
    """

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.host == "t.me":
            return httpx.Response(200, text=telegram_html)
        assert request.url.path == "/tg/j-22685"
        return httpx.Response(200, text=detail_html)

    async def collect():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await collect_devkg(client=client)

    snapshot = asyncio.run(collect())
    item = snapshot.vacancies[0]
    assert snapshot.details_loaded == 1
    assert snapshot.details_failed == 0
    assert item.company_name == "ACME KG"
    assert item.vacancy.title == "Senior DevOps Engineer"
    assert item.vacancy.description == "Docker, Kubernetes and Terraform."
    assert item.vacancy.url == "https://t.me/findwork/58899"
    assert item.vacancy.details_url == "https://devkg.com/tg/j-22685"


def test_market_import_merges_equivalent_company_names_and_refreshes_details(db_session):
    observed_at = datetime(2026, 8, 27, 10, tzinfo=UTC)
    source = SourceInput(platform="Telegram / DevKG", url="https://t.me/s/findwork")

    def snapshot(company_name: str, description: str, *, details: bool):
        return CollectedDevKGVacancies(
            source=source,
            vacancies=[
                DevKGVacancy(
                    company_name=company_name,
                    vacancy=VacancyInput(
                        external_id="j-42",
                        title="DevOps Engineer",
                        description=description,
                        url="https://t.me/findwork/42",
                        details_url="https://devkg.com/tg/j-42" if details else None,
                        published_at=observed_at,
                    ),
                )
            ],
            collected_at=observed_at,
            messages_scanned=1,
        )

    first = import_devkg_market_snapshot(
        db_session,
        snapshot("Red Petroleum", "Short feed post", details=False),
        recalculate_days=30,
    )
    second = import_devkg_market_snapshot(
        db_session,
        snapshot("Redpetroleum", "Docker, Kubernetes and Terraform", details=True),
        recalculate_days=30,
    )

    assert first.companies_created == 1
    assert second.companies_created == 0
    assert second.companies_touched == 1
    assert db_session.scalar(select(func.count()).select_from(Company)) == 1
    vacancy = db_session.scalar(select(Vacancy))
    document = db_session.scalar(select(Document))
    assert vacancy.details_url == "https://devkg.com/tg/j-42"
    assert {"Docker", "Kubernetes", "Terraform"}.issubset(vacancy.skills)
    assert document.raw_text == "Docker, Kubernetes and Terraform"


def test_devkg_api_imports_multiple_companies_and_lists_market_vacancies(client, monkeypatch):
    observed_at = datetime(2026, 8, 27, 10, tzinfo=UTC)
    source = SourceInput(platform="Telegram / DevKG", url="https://t.me/s/findwork")
    items = [
        DevKGVacancy(
            company_name=company,
            vacancy=VacancyInput(
                external_id=external_id,
                title=title,
                description=f"{company}: {title}\nhttps://devkg.com/tg/{external_id}",
                url=f"https://t.me/findwork/{message_id}",
                location="Bishkek",
                country="Kyrgyzstan",
                published_at=observed_at,
            ),
        )
        for company, external_id, title, message_id in (
            ("Acme KG", "j-1", "Python Developer", 1),
            ("Beta KG", "j-2", "QA Engineer", 2),
            ('ЗАО "Банк Компаньон"', "j-3", "Data Analyst", 3),
        )
    ]

    collector_arguments = {}

    async def fake_collector(**kwargs):
        collector_arguments.update(kwargs)
        return CollectedDevKGVacancies(
            source=source,
            vacancies=items,
            collected_at=observed_at,
            messages_scanned=2,
            next_before_message_id=58000,
        )

    monkeypatch.setattr(market_routes, "collect_devkg", fake_collector)
    response = client.post(
        "/api/v1/collectors/devkg",
        json={
            "pages": 1,
            "limit": 100,
            "recalculate_days": 30,
            "before_message_id": 59000,
        },
    )
    assert response.status_code == 200, response.text
    assert response.json()["vacancies_found"] == 3
    assert response.json()["companies_created"] == 3
    assert response.json()["imported"] == 3
    assert response.json()["next_before_message_id"] == 58000
    assert response.json()["reached_history_end"] is False
    assert collector_arguments["before_message_id"] == 59000
    run_id = response.json()["collector_run_id"]
    run = client.get(f"/api/v1/collector-runs/{run_id}")
    assert run.status_code == 200
    assert run.json()["status"] == "succeeded"
    assert run.json()["collector"] == "devkg"
    assert run.json()["metrics"]["imported"] == 3

    vacancies = client.get("/api/v1/market/vacancies").json()
    assert {(item["company_name"], item["title"]) for item in vacancies} == {
        ("Acme KG", "Python Developer"),
        ("Beta KG", "QA Engineer"),
        ('ЗАО "Банк Компаньон"', "Data Analyst"),
    }

    duplicate = client.post("/api/v1/collectors/devkg", json={"pages": 1, "limit": 100})
    assert duplicate.status_code == 200
    assert duplicate.json()["imported"] == 0
    assert duplicate.json()["duplicates"] == 3


def test_devkg_api_records_failed_collector_run(client, monkeypatch):
    async def failed_collector(**_kwargs):
        raise CollectorError("DevKG is temporarily unavailable")

    monkeypatch.setattr(market_routes, "collect_devkg", failed_collector)
    response = client.post("/api/v1/collectors/devkg", json={"pages": 1, "limit": 10})
    assert response.status_code == 502

    runs = client.get("/api/v1/collector-runs?status=failed").json()
    assert len(runs) == 1
    assert runs[0]["collector"] == "devkg"
    assert runs[0]["error_message"] == "DevKG is temporarily unavailable"
    assert runs[0]["finished_at"] is not None

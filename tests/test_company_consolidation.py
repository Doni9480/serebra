from datetime import UTC, datetime

from sqlalchemy import func, select

from backend.db.models import (
    Company,
    CompanyMerge,
    Document,
    Event,
    Source,
    Vacancy,
)
from backend.schemas.vacancy import SourceInput, VacancyInput
from backend.services.collector_runs import start_collector_run
from backend.services.ingestion import import_vacancies


def test_company_duplicates_can_be_previewed_and_consolidated(client, db_session):
    canonical = Company(name="Red Petroleum")
    duplicate = Company(name="Red-Petroleum", domain="red.example")
    db_session.add_all([canonical, duplicate])
    db_session.flush()
    canonical_id = canonical.id
    duplicate_id = duplicate.id
    source = SourceInput(platform="Telegram / DevKG", url="https://t.me/s/findwork")
    published_at = datetime(2026, 8, 20, 10, tzinfo=UTC)

    for company, description in (
        (canonical, "Short public vacancy"),
        (duplicate, "Longer public vacancy with Python and PostgreSQL"),
    ):
        vacancies = [
            VacancyInput(
                external_id="j-merge-1",
                title="Backend Engineer",
                description=description,
                url="https://t.me/findwork/500",
                published_at=published_at,
            )
        ]
        if company is duplicate:
            vacancies.append(
                VacancyInput(
                    external_id="j-merge-2",
                    title="QA Engineer",
                    description="A distinct vacancy that must be preserved",
                    url="https://t.me/findwork/501",
                    published_at=published_at,
                )
            )
        import_vacancies(
            db_session,
            company,
            source,
            vacancies,
            recalculate_days=30,
            observed_at=published_at,
        )
    run = start_collector_run(
        db_session,
        collector="greenhouse",
        source_url="https://example.test/jobs",
        company_id=duplicate_id,
        triggered_by="test",
    )
    db_session.commit()

    groups = client.get("/api/v1/companies/duplicates")
    assert groups.status_code == 200
    assert groups.json()[0]["canonical_company_id"] == canonical_id
    assert {item["id"] for item in groups.json()[0]["companies"]} == {
        canonical_id,
        duplicate_id,
    }

    preview = client.post("/api/v1/companies/consolidate", json={})
    assert preview.status_code == 200
    assert preview.json()["applied"] is False
    assert preview.json()["groups_found"] == 1
    assert db_session.scalar(select(func.count()).select_from(Company)) == 2

    applied = client.post(
        "/api/v1/companies/consolidate",
        json={"apply": True, "recalculate_days": 30},
    )
    assert applied.status_code == 200, applied.text
    result = applied.json()
    assert result["groups_merged"] == 1
    assert result["companies_merged"] == 1
    assert result["documents_moved"] == 1
    assert result["duplicate_documents_removed"] == 1
    assert result["duplicate_vacancies_removed"] == 1
    assert result["duplicate_events_removed"] == 1
    assert result["redirects_created"] == 1

    assert db_session.scalar(select(func.count()).select_from(Company)) == 1
    assert db_session.scalar(select(func.count()).select_from(Source)) == 1
    assert db_session.scalar(select(func.count()).select_from(Document)) == 2
    assert db_session.scalar(select(func.count()).select_from(Vacancy)) == 2
    assert db_session.scalar(select(func.count()).select_from(Event)) == 2
    db_session.refresh(canonical)
    assert canonical.domain == "red.example"

    redirect = db_session.scalar(
        select(CompanyMerge).where(CompanyMerge.merged_company_id == duplicate_id)
    )
    assert redirect is not None
    assert redirect.canonical_company_id == canonical_id
    db_session.refresh(run)
    assert run.company_id == canonical_id

    old_profile = client.get(f"/api/v1/companies/{duplicate_id}")
    assert old_profile.status_code == 200
    assert old_profile.json()["id"] == canonical_id
    rejected_duplicate = client.post(
        "/api/v1/companies",
        json={"name": "RED PETROLEUM"},
    )
    assert rejected_duplicate.status_code == 409

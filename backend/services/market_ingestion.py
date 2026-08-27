from collections import defaultdict
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.collectors.devkg import CollectedDevKGVacancies, DevKGVacancy
from backend.db.models import Company
from backend.services.company_consolidation import find_company_by_identity
from backend.services.company_normalization import normalize_company_name
from backend.services.ingestion import import_vacancies


@dataclass(frozen=True)
class MarketImportResult:
    received: int
    companies_touched: int
    companies_created: int
    imported: int
    duplicates: int
    events_created: int


def _company(session: Session, name: str) -> tuple[Company, bool]:
    normalized_name = normalize_company_name(name)
    company = session.scalar(select(Company).where(Company.name == normalized_name))
    if company is None:
        company = find_company_by_identity(session, normalized_name)
    if company is not None:
        return company, False
    company = Company(name=normalized_name)
    session.add(company)
    session.flush()
    return company, True


def import_devkg_market_snapshot(
    session: Session,
    snapshot: CollectedDevKGVacancies,
    *,
    recalculate_days: int,
) -> MarketImportResult:
    by_company: dict[str, list[DevKGVacancy]] = defaultdict(list)
    for item in snapshot.vacancies:
        by_company[item.company_name].append(item)

    companies_created = 0
    imported = 0
    duplicates = 0
    events_created = 0
    touched_company_ids: set[int] = set()
    for company_name, items in by_company.items():
        company, created = _company(session, company_name)
        touched_company_ids.add(company.id)
        companies_created += int(created)
        result = import_vacancies(
            session,
            company,
            snapshot.source,
            [item.vacancy for item in items],
            recalculate_days=recalculate_days,
            complete_snapshot=False,
            observed_at=snapshot.collected_at,
        )
        imported += result.imported
        duplicates += result.duplicates
        events_created += result.events_created

    return MarketImportResult(
        received=len(snapshot.vacancies),
        companies_touched=len(touched_company_ids),
        companies_created=companies_created,
        imported=imported,
        duplicates=duplicates,
        events_created=events_created,
    )

import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from backend.db.base import utcnow
from backend.db.models import Company, Document, Event, Source, Vacancy
from backend.schemas.vacancy import SourceInput, VacancyInput
from backend.services.intelligence import recalculate_intelligence
from backend.services.normalization import normalize_vacancy


@dataclass(frozen=True)
class ImportResult:
    received: int
    imported: int
    duplicates: int
    closed: int
    reopened: int
    events_created: int
    signals_created: int
    hypotheses_created: int


def _content_hash(vacancy: VacancyInput) -> str:
    canonical = json.dumps(
        {
            "title": vacancy.title,
            "description": vacancy.description,
            "url": vacancy.url,
            "published_at": vacancy.published_at.isoformat(),
        },
        ensure_ascii=False,
        sort_keys=True,
    )
    return hashlib.sha256(canonical.encode()).hexdigest()


def _external_id(vacancy: VacancyInput) -> str:
    if vacancy.external_id:
        return vacancy.external_id
    return hashlib.sha256(vacancy.url.encode()).hexdigest()[:32]


def _get_or_create_source(session: Session, company_id: int, source: SourceInput) -> Source:
    existing = session.scalar(
        select(Source).where(
            Source.company_id == company_id,
            Source.type == "vacancy",
            Source.url == source.url,
        )
    )
    if existing:
        return existing
    value = Source(
        company_id=company_id,
        type="vacancy",
        platform=source.platform,
        url=source.url,
    )
    session.add(value)
    session.flush()
    return value


def _aware(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def _lifecycle_event(
    *, vacancy: Vacancy, event_type: str, event_date: datetime, source_url: str
) -> Event:
    return Event(
        company_id=vacancy.company_id,
        document_id=vacancy.document_id,
        event_type=event_type,
        event_date=event_date,
        properties={
            "vacancy_id": vacancy.id,
            "title": vacancy.title,
            "normalized_title": vacancy.normalized_title,
            "location": vacancy.location,
            "country": vacancy.country,
            "source_url": source_url,
            "details_url": vacancy.details_url,
        },
        confidence=1.0,
        extractor_version="snapshot-v1",
    )


def _refresh_duplicate(
    document: Document,
    item: VacancyInput,
    *,
    content_hash: str,
    observation_time: datetime,
) -> None:
    """Enrich an already observed vacancy when a later poll has fuller source data."""
    vacancy = document.vacancy
    if vacancy is None:
        return
    vacancy.last_seen_at = observation_time
    if item.details_url:
        vacancy.details_url = item.details_url
    if len(item.description) <= len(document.raw_text) and not item.details_url:
        return

    normalized = normalize_vacancy(
        title=item.title,
        description=item.description,
        supplied_title=item.normalized_title,
        supplied_seniority=item.seniority,
        supplied_skills=item.skills,
        supplied_department=item.department,
        supplied_remote_type=item.remote_type,
    )
    document.url = item.url
    document.title = item.title
    document.raw_text = item.description
    document.published_at = item.published_at
    document.content_hash = content_hash
    vacancy.title = item.title
    vacancy.normalized_title = normalized.title
    vacancy.location = item.location or vacancy.location
    vacancy.country = item.country or vacancy.country
    vacancy.salary_from = item.salary_from if item.salary_from is not None else vacancy.salary_from
    vacancy.salary_to = item.salary_to if item.salary_to is not None else vacancy.salary_to
    vacancy.currency = item.currency or vacancy.currency
    vacancy.skills = normalized.skills
    vacancy.seniority = normalized.seniority
    vacancy.experience = item.experience or vacancy.experience
    vacancy.department = normalized.department
    vacancy.employment_type = item.employment_type or vacancy.employment_type
    vacancy.remote_type = normalized.remote_type
    vacancy.source_url = item.url
    vacancy.published_at = item.published_at


def import_vacancies(
    session: Session,
    company: Company,
    source_input: SourceInput,
    vacancies: list[VacancyInput],
    *,
    recalculate_days: int,
    complete_snapshot: bool = False,
    observed_at: datetime | None = None,
) -> ImportResult:
    source = _get_or_create_source(session, company.id, source_input)
    observation_time = _aware(observed_at or utcnow())
    imported = 0
    duplicates = 0
    closed = 0
    reopened = 0
    events_created = 0
    observed_external_ids: set[str] = set()

    for item in vacancies:
        content_hash = _content_hash(item)
        external_id = _external_id(item)
        observed_external_ids.add(external_id)
        duplicate = session.scalar(
            select(Document).where(
                Document.source_id == source.id,
                or_(
                    Document.external_id == external_id,
                    Document.content_hash == content_hash,
                ),
            )
        )
        if duplicate is not None:
            duplicates += 1
            observed_external_ids.add(duplicate.external_id)
            _refresh_duplicate(
                duplicate,
                item,
                content_hash=content_hash,
                observation_time=observation_time,
            )
            if complete_snapshot and duplicate.vacancy is not None:
                vacancy = duplicate.vacancy
                vacancy.last_seen_at = observation_time
                if vacancy.status == "closed":
                    vacancy.status = "active"
                    vacancy.closed_at = None
                    session.add(
                        _lifecycle_event(
                            vacancy=vacancy,
                            event_type="job_reopening",
                            event_date=observation_time,
                            source_url=item.url,
                        )
                    )
                    reopened += 1
                    events_created += 1
            continue

        normalized = normalize_vacancy(
            title=item.title,
            description=item.description,
            supplied_title=item.normalized_title,
            supplied_seniority=item.seniority,
            supplied_skills=item.skills,
            supplied_department=item.department,
            supplied_remote_type=item.remote_type,
        )
        document = Document(
            company_id=company.id,
            source_id=source.id,
            external_id=external_id,
            url=item.url,
            title=item.title,
            raw_text=item.description,
            published_at=item.published_at,
            collected_at=observation_time,
            content_hash=content_hash,
        )
        session.add(document)
        session.flush()
        vacancy = Vacancy(
            company_id=company.id,
            document_id=document.id,
            title=item.title,
            normalized_title=normalized.title,
            location=item.location,
            country=item.country,
            salary_from=item.salary_from,
            salary_to=item.salary_to,
            currency=item.currency,
            skills=normalized.skills,
            seniority=normalized.seniority,
            experience=item.experience,
            department=normalized.department,
            employment_type=item.employment_type,
            remote_type=normalized.remote_type,
            source_url=item.url,
            details_url=item.details_url,
            published_at=item.published_at,
            status="active",
            first_seen_at=observation_time,
            last_seen_at=observation_time,
        )
        session.add(vacancy)
        session.flush()
        session.add(
            Event(
                company_id=company.id,
                document_id=document.id,
                event_type="job_opening",
                event_date=item.published_at,
                properties={
                    "vacancy_id": vacancy.id,
                    "title": item.title,
                    "normalized_title": normalized.title,
                    "skills": normalized.skills,
                    "seniority": normalized.seniority,
                    "department": normalized.department,
                    "location": item.location,
                    "country": item.country,
                    "remote_type": normalized.remote_type,
                    "source_url": item.url,
                    "details_url": item.details_url,
                },
                confidence=1.0,
                extractor_version="rules-v1",
            )
        )
        imported += 1
        events_created += 1

    if complete_snapshot:
        active_vacancies = session.scalars(
            select(Vacancy)
            .join(Document, Vacancy.document_id == Document.id)
            .where(Document.source_id == source.id, Vacancy.status == "active")
        )
        for vacancy in active_vacancies:
            external_id = vacancy.document.external_id
            if external_id in observed_external_ids:
                continue
            vacancy.status = "closed"
            vacancy.closed_at = observation_time
            session.add(
                _lifecycle_event(
                    vacancy=vacancy,
                    event_type="job_closing",
                    event_date=observation_time,
                    source_url=vacancy.source_url,
                )
            )
            closed += 1
            events_created += 1

    session.flush()
    intelligence = recalculate_intelligence(session, company.id, days=recalculate_days)
    return ImportResult(
        received=len(vacancies),
        imported=imported,
        duplicates=duplicates,
        closed=closed,
        reopened=reopened,
        events_created=events_created,
        signals_created=intelligence.signals_created,
        hypotheses_created=intelligence.hypotheses_created,
    )

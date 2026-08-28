from collections import defaultdict
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from backend.db.models import (
    CollectorRun,
    Company,
    CompanyMerge,
    Document,
    Event,
    GitHubRepository,
    Hypothesis,
    Signal,
    Source,
    Vacancy,
    WebPublication,
)
from backend.services.company_normalization import company_identity_key
from backend.services.github_intelligence import recalculate_github_intelligence
from backend.services.intelligence import recalculate_intelligence
from backend.services.web_intelligence import recalculate_publication_intelligence


@dataclass(frozen=True)
class DuplicateCompanyCandidate:
    id: int
    name: str
    domain: str | None
    vacancy_count: int
    github_repository_count: int
    publication_count: int


@dataclass(frozen=True)
class DuplicateCompanyGroup:
    identity_key: str
    canonical_company_id: int
    companies: list[DuplicateCompanyCandidate]


@dataclass
class ConsolidationMetrics:
    groups_merged: int = 0
    companies_merged: int = 0
    sources_moved: int = 0
    documents_moved: int = 0
    duplicate_documents_removed: int = 0
    duplicate_vacancies_removed: int = 0
    duplicate_events_removed: int = 0
    redirects_created: int = 0


def _aware(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def find_company_by_identity(session: Session, name: str) -> Company | None:
    identity_key = company_identity_key(name)
    if not identity_key:
        return None
    return next(
        (
            company
            for company in session.scalars(select(Company).order_by(Company.id))
            if company_identity_key(company.name) == identity_key
        ),
        None,
    )


def duplicate_company_groups(session: Session) -> list[DuplicateCompanyGroup]:
    vacancy_counts = dict(
        session.execute(
            select(Vacancy.company_id, func.count(Vacancy.id)).group_by(Vacancy.company_id)
        )
        .tuples()
        .all()
    )
    github_repository_counts = dict(
        session.execute(
            select(GitHubRepository.company_id, func.count(GitHubRepository.id)).group_by(
                GitHubRepository.company_id
            )
        )
        .tuples()
        .all()
    )
    publication_counts = dict(
        session.execute(
            select(WebPublication.company_id, func.count(WebPublication.id)).group_by(
                WebPublication.company_id
            )
        )
        .tuples()
        .all()
    )
    grouped: dict[str, list[Company]] = defaultdict(list)
    for company in session.scalars(select(Company).order_by(Company.id)):
        identity_key = company_identity_key(company.name)
        if identity_key:
            grouped[identity_key].append(company)

    result = []
    for identity_key, companies in grouped.items():
        if len(companies) < 2:
            continue
        candidates = [
            DuplicateCompanyCandidate(
                id=company.id,
                name=company.name,
                domain=company.domain,
                vacancy_count=vacancy_counts.get(company.id, 0),
                github_repository_count=github_repository_counts.get(company.id, 0),
                publication_count=publication_counts.get(company.id, 0),
            )
            for company in companies
        ]
        result.append(
            DuplicateCompanyGroup(
                identity_key=identity_key,
                canonical_company_id=companies[0].id,
                companies=candidates,
            )
        )
    return result


def _merge_vacancy(target: Vacancy, duplicate: Vacancy) -> None:
    nullable_fields = (
        "location",
        "country",
        "salary_from",
        "salary_to",
        "currency",
        "seniority",
        "experience",
        "department",
        "employment_type",
        "remote_type",
        "details_url",
    )
    for field in nullable_fields:
        if getattr(target, field) is None and getattr(duplicate, field) is not None:
            setattr(target, field, getattr(duplicate, field))
    target.skills = list(dict.fromkeys([*target.skills, *duplicate.skills]))
    target.first_seen_at = min(_aware(target.first_seen_at), _aware(duplicate.first_seen_at))
    target.last_seen_at = max(_aware(target.last_seen_at), _aware(duplicate.last_seen_at))
    if duplicate.status == "active":
        target.status = "active"
        target.closed_at = None
    elif target.status == "closed" and duplicate.closed_at is not None:
        if target.closed_at is None or _aware(duplicate.closed_at) > _aware(target.closed_at):
            target.closed_at = duplicate.closed_at


def _merge_document(
    session: Session,
    target: Document,
    duplicate: Document,
    canonical_company_id: int,
    metrics: ConsolidationMetrics,
) -> None:
    target.company_id = canonical_company_id
    target_vacancy = target.vacancy
    duplicate_vacancy = duplicate.vacancy
    target_repository = target.github_repository
    duplicate_repository = duplicate.github_repository
    target_publication = target.web_publication
    duplicate_publication = duplicate.web_publication
    target_event_keys = {(event.event_type, _aware(event.event_date)) for event in target.events}
    for event in list(duplicate.events):
        key = (event.event_type, _aware(event.event_date))
        if key in target_event_keys:
            metrics.duplicate_events_removed += 1
            continue
        properties = dict(event.properties)
        if duplicate_vacancy is not None and target_vacancy is not None:
            if properties.get("vacancy_id") == duplicate_vacancy.id:
                properties["vacancy_id"] = target_vacancy.id
        if duplicate_publication is not None and target_publication is not None:
            if properties.get("publication_id") == duplicate_publication.id:
                properties["publication_id"] = target_publication.id
        event.properties = properties
        event.company_id = canonical_company_id
        event.document = target
        target_event_keys.add(key)

    if duplicate_vacancy is not None and target_vacancy is not None:
        _merge_vacancy(target_vacancy, duplicate_vacancy)
        metrics.duplicate_vacancies_removed += 1
    elif duplicate_vacancy is not None:
        duplicate_vacancy.company_id = canonical_company_id
        duplicate_vacancy.document = target

    if duplicate_repository is not None and target_repository is None:
        duplicate_repository.company_id = canonical_company_id
        duplicate_repository.document = target

    if duplicate_publication is not None and target_publication is not None:
        target_publication.categories = list(
            dict.fromkeys([*target_publication.categories, *duplicate_publication.categories])
        )
        target_publication.topics = list(
            dict.fromkeys([*target_publication.topics, *duplicate_publication.topics])
        )
        target_publication.first_seen_at = min(
            _aware(target_publication.first_seen_at),
            _aware(duplicate_publication.first_seen_at),
        )
        target_publication.last_seen_at = max(
            _aware(target_publication.last_seen_at),
            _aware(duplicate_publication.last_seen_at),
        )
    elif duplicate_publication is not None:
        duplicate_publication.company_id = canonical_company_id
        duplicate_publication.document = target

    session.delete(duplicate)
    metrics.duplicate_documents_removed += 1


def _merge_source(
    session: Session,
    canonical: Company,
    duplicate_source: Source,
    target_source: Source | None,
    metrics: ConsolidationMetrics,
) -> Source:
    duplicate_documents = list(
        session.scalars(
            select(Document).where(Document.source_id == duplicate_source.id).order_by(Document.id)
        )
    )
    if target_source is None:
        duplicate_source.company = canonical
        for document in duplicate_documents:
            document.company_id = canonical.id
            if document.vacancy is not None:
                document.vacancy.company_id = canonical.id
            if document.github_repository is not None:
                document.github_repository.company_id = canonical.id
            if document.web_publication is not None:
                document.web_publication.company_id = canonical.id
            for event in document.events:
                event.company_id = canonical.id
            metrics.documents_moved += 1
        metrics.sources_moved += 1
        return duplicate_source

    target_documents = list(
        session.scalars(
            select(Document).where(Document.source_id == target_source.id).order_by(Document.id)
        )
    )
    by_external_id = {document.external_id: document for document in target_documents}
    by_hash = {document.content_hash: document for document in target_documents}
    for document in duplicate_documents:
        target = by_external_id.get(document.external_id) or by_hash.get(document.content_hash)
        if target is not None:
            _merge_document(session, target, document, canonical.id, metrics)
            continue
        document.source = target_source
        document.company_id = canonical.id
        if document.vacancy is not None:
            document.vacancy.company_id = canonical.id
        if document.github_repository is not None:
            document.github_repository.company_id = canonical.id
        if document.web_publication is not None:
            document.web_publication.company_id = canonical.id
        for event in document.events:
            event.company_id = canonical.id
        by_external_id[document.external_id] = document
        by_hash[document.content_hash] = document
        metrics.documents_moved += 1
    session.flush()
    session.delete(duplicate_source)
    return target_source


def _merge_company(
    session: Session,
    canonical: Company,
    duplicate: Company,
    metrics: ConsolidationMetrics,
) -> None:
    merged_domain = duplicate.domain
    if canonical.domain is None and merged_domain is not None:
        duplicate.domain = None
        session.flush()
        canonical.domain = merged_domain
    for field in ("description", "industry", "country"):
        if getattr(canonical, field) is None and getattr(duplicate, field) is not None:
            setattr(canonical, field, getattr(duplicate, field))

    canonical_sources = {
        (source.type, source.url): source
        for source in session.scalars(select(Source).where(Source.company_id == canonical.id))
    }
    for duplicate_source in list(
        session.scalars(select(Source).where(Source.company_id == duplicate.id).order_by(Source.id))
    ):
        key = (duplicate_source.type, duplicate_source.url)
        canonical_sources[key] = _merge_source(
            session,
            canonical,
            duplicate_source,
            canonical_sources.get(key),
            metrics,
        )

    for event in session.scalars(
        select(Event).where(Event.company_id == duplicate.id, Event.document_id.is_(None))
    ):
        event.company_id = canonical.id
    for run in session.scalars(select(CollectorRun).where(CollectorRun.company_id == duplicate.id)):
        run.company_id = canonical.id

    for repository in session.scalars(
        select(GitHubRepository).where(GitHubRepository.company_id == duplicate.id)
    ):
        repository.company_id = canonical.id

    for publication in session.scalars(
        select(WebPublication).where(WebPublication.company_id == duplicate.id)
    ):
        publication.company_id = canonical.id

    for hypothesis in session.scalars(
        select(Hypothesis).where(Hypothesis.company_id == duplicate.id)
    ):
        session.delete(hypothesis)
    session.flush()
    for signal in session.scalars(select(Signal).where(Signal.company_id == duplicate.id)):
        session.delete(signal)
    session.flush()

    summary = {
        "canonical_company_id": canonical.id,
        "merged_company_id": duplicate.id,
    }
    session.add(
        CompanyMerge(
            canonical_company_id=canonical.id,
            merged_company_id=duplicate.id,
            merged_name=duplicate.name,
            merged_domain=merged_domain,
            identity_key=company_identity_key(duplicate.name),
            summary=summary,
        )
    )
    session.flush()
    session.delete(duplicate)
    session.flush()
    metrics.companies_merged += 1
    metrics.redirects_created += 1


def consolidate_duplicate_companies(
    session: Session,
    groups: list[DuplicateCompanyGroup],
    *,
    recalculate_days: int,
) -> ConsolidationMetrics:
    metrics = ConsolidationMetrics()
    for group in groups:
        canonical = session.get(Company, group.canonical_company_id)
        if canonical is None:
            continue
        merged_in_group = False
        for candidate in group.companies:
            if candidate.id == canonical.id:
                continue
            duplicate = session.get(Company, candidate.id)
            if duplicate is None:
                continue
            if company_identity_key(duplicate.name) != group.identity_key:
                continue
            _merge_company(session, canonical, duplicate, metrics)
            merged_in_group = True
        if merged_in_group:
            recalculate_intelligence(session, canonical.id, days=recalculate_days)
            recalculate_github_intelligence(session, canonical.id, days=recalculate_days)
            recalculate_publication_intelligence(session, canonical.id, days=recalculate_days)
            metrics.groups_merged += 1
    return metrics

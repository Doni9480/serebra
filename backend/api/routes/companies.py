from collections import Counter
from datetime import UTC, datetime, timedelta

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from backend.api.serializers import hypothesis_read, signal_read
from backend.collectors.github import GITHUB_API_ROOT, collect_github_repositories
from backend.collectors.greenhouse import GREENHOUSE_API_ROOT, CollectorError, collect_greenhouse
from backend.collectors.web_feed import collect_web_feed
from backend.core.config import get_settings
from backend.db.base import get_session
from backend.db.models import (
    CollectorRun,
    Company,
    CompanyMerge,
    Event,
    GitHubRepository,
    Hypothesis,
    HypothesisEvidence,
    Signal,
    Vacancy,
    WebPublication,
)
from backend.schemas.company import (
    CompanyConsolidationRead,
    CompanyConsolidationRequest,
    CompanyCreate,
    CompanyDuplicateGroup,
    CompanyRead,
    CompanySummary,
)
from backend.schemas.github import (
    GitHubCollectRequest,
    GitHubCollectResponse,
    GitHubRepositoryRead,
    GitHubTechnologyTrend,
)
from backend.schemas.intelligence import (
    EventRead,
    HiringAnalytics,
    HiringPoint,
    HypothesisRead,
    SignalRead,
    TechnologyTrend,
    TimelineItem,
)
from backend.schemas.vacancy import (
    GreenhouseCollectRequest,
    GreenhouseCollectResponse,
    VacancyImportRequest,
    VacancyImportResponse,
    VacancyRead,
)
from backend.schemas.web import (
    PublicationTopicTrend,
    WebFeedCollectRequest,
    WebFeedCollectResponse,
    WebPublicationDetail,
)
from backend.services.collector_runs import finish_collector_run, start_collector_run
from backend.services.company_consolidation import (
    consolidate_duplicate_companies,
    duplicate_company_groups,
    find_company_by_identity,
)
from backend.services.company_normalization import normalize_company_name
from backend.services.github_ingestion import import_github_snapshot
from backend.services.github_intelligence import github_technology_trends
from backend.services.ingestion import import_vacancies
from backend.services.intelligence import percentage_change, period_vacancies
from backend.services.web_ingestion import import_web_feed
from backend.services.web_intelligence import publication_topic_trends

router = APIRouter(prefix="/companies", tags=["companies"])


def _company_or_404(session: Session, company_id: int) -> Company:
    company = session.get(Company, company_id)
    if company is None:
        redirect = session.scalar(
            select(CompanyMerge).where(CompanyMerge.merged_company_id == company_id)
        )
        if redirect is not None:
            company = session.get(Company, redirect.canonical_company_id)
    if company is None:
        raise HTTPException(status_code=404, detail="Company not found")
    return company


def _summary(session: Session, company: Company) -> CompanySummary:
    counts = {
        "vacancy_count": session.scalar(
            select(func.count(Vacancy.id)).where(Vacancy.company_id == company.id)
        )
        or 0,
        "open_vacancy_count": session.scalar(
            select(func.count(Vacancy.id)).where(
                Vacancy.company_id == company.id, Vacancy.status == "active"
            )
        )
        or 0,
        "closed_vacancy_count": session.scalar(
            select(func.count(Vacancy.id)).where(
                Vacancy.company_id == company.id, Vacancy.status == "closed"
            )
        )
        or 0,
        "signal_count": session.scalar(
            select(func.count(Signal.id)).where(Signal.company_id == company.id)
        )
        or 0,
        "hypothesis_count": session.scalar(
            select(func.count(Hypothesis.id)).where(Hypothesis.company_id == company.id)
        )
        or 0,
        "github_repository_count": session.scalar(
            select(func.count(GitHubRepository.id)).where(
                GitHubRepository.company_id == company.id,
                GitHubRepository.status != "unavailable",
            )
        )
        or 0,
        "publication_count": session.scalar(
            select(func.count(WebPublication.id)).where(WebPublication.company_id == company.id)
        )
        or 0,
    }
    company_data = CompanyRead.model_validate(company).model_dump()
    return CompanySummary(**company_data, **counts)


@router.post("", response_model=CompanyRead, status_code=status.HTTP_201_CREATED)
async def create_company(payload: CompanyCreate, session: Session = Depends(get_session)):
    values = payload.model_dump()
    values["name"] = normalize_company_name(payload.name)
    if find_company_by_identity(session, values["name"]) is not None:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A company with an equivalent normalized name already exists",
        )
    company = Company(**values)
    session.add(company)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="A company with this name or domain already exists",
        ) from exc
    return company


@router.get("", response_model=list[CompanySummary])
async def list_companies(
    search: str | None = Query(default=None, max_length=200),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    session: Session = Depends(get_session),
):
    statement = select(Company).order_by(Company.name).offset(offset).limit(limit)
    if search:
        statement = statement.where(Company.name.ilike(f"%{search}%"))
    return [_summary(session, company) for company in session.scalars(statement)]


@router.get("/duplicates", response_model=list[CompanyDuplicateGroup])
async def list_duplicate_companies(session: Session = Depends(get_session)):
    return duplicate_company_groups(session)


@router.post("/consolidate", response_model=CompanyConsolidationRead)
async def consolidate_companies(
    payload: CompanyConsolidationRequest,
    session: Session = Depends(get_session),
):
    groups = duplicate_company_groups(session)
    if not payload.apply:
        return CompanyConsolidationRead(
            applied=False,
            groups_found=len(groups),
            groups_merged=0,
            companies_merged=0,
            sources_moved=0,
            documents_moved=0,
            duplicate_documents_removed=0,
            duplicate_vacancies_removed=0,
            duplicate_events_removed=0,
            redirects_created=0,
            groups=groups,
        )
    metrics = consolidate_duplicate_companies(
        session,
        groups,
        recalculate_days=payload.recalculate_days,
    )
    session.commit()
    return CompanyConsolidationRead(
        applied=True,
        groups_found=len(groups),
        groups=groups,
        **metrics.__dict__,
    )


@router.get("/{company_id}", response_model=CompanySummary)
async def get_company(company_id: int, session: Session = Depends(get_session)):
    return _summary(session, _company_or_404(session, company_id))


@router.post(
    "/{company_id}/vacancies/import",
    response_model=VacancyImportResponse,
    status_code=status.HTTP_201_CREATED,
)
async def ingest_vacancies(
    company_id: int,
    payload: VacancyImportRequest,
    session: Session = Depends(get_session),
):
    company = _company_or_404(session, company_id)
    result = import_vacancies(
        session,
        company,
        payload.source,
        payload.vacancies,
        recalculate_days=payload.recalculate_days,
    )
    session.commit()
    return VacancyImportResponse(company_id=company.id, **result.__dict__)


@router.post(
    "/{company_id}/vacancies/collect/greenhouse",
    response_model=GreenhouseCollectResponse,
)
async def collect_greenhouse_vacancies(
    company_id: int,
    payload: GreenhouseCollectRequest,
    session: Session = Depends(get_session),
):
    company = _company_or_404(session, company_id)
    settings = get_settings()
    source_url = f"{GREENHOUSE_API_ROOT}/{payload.board_token}/jobs"
    run = start_collector_run(
        session,
        collector="greenhouse",
        source_url=source_url,
        company_id=company.id,
        triggered_by="api",
        parameters=payload.model_dump(),
    )
    session.commit()
    try:
        snapshot = await collect_greenhouse(
            payload.board_token,
            timeout_seconds=settings.collector_timeout_seconds,
            max_jobs=settings.collector_max_jobs,
        )
    except CollectorError as exc:
        finish_collector_run(run, status="failed", error_message=str(exc))
        session.commit()
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc
    except Exception as exc:
        finish_collector_run(run, status="failed", error_message=str(exc))
        session.commit()
        raise

    try:
        result = import_vacancies(
            session,
            company,
            snapshot.source,
            snapshot.vacancies,
            recalculate_days=payload.recalculate_days,
            complete_snapshot=True,
            observed_at=snapshot.collected_at,
        )
        finish_collector_run(run, status="succeeded", metrics=result.__dict__)
        session.commit()
    except Exception as exc:
        session.rollback()
        failed_run = session.get(CollectorRun, run.id)
        if failed_run is not None:
            finish_collector_run(failed_run, status="failed", error_message=str(exc))
            session.commit()
        raise
    return GreenhouseCollectResponse(
        collector_run_id=run.id,
        company_id=company.id,
        platform=snapshot.source.platform,
        board_token=payload.board_token,
        source_url=snapshot.source.url,
        collected_at=snapshot.collected_at,
        **result.__dict__,
    )


@router.post("/{company_id}/collectors/github", response_model=GitHubCollectResponse)
async def collect_company_github(
    company_id: int,
    payload: GitHubCollectRequest,
    session: Session = Depends(get_session),
):
    company = _company_or_404(session, company_id)
    settings = get_settings()
    source_url = f"{GITHUB_API_ROOT}/orgs/{payload.organization}/repos"
    run = start_collector_run(
        session,
        collector="github",
        source_url=source_url,
        company_id=company.id,
        triggered_by="api",
        parameters={**payload.model_dump(), "token_configured": bool(settings.github_token)},
    )
    session.commit()
    try:
        snapshot = await collect_github_repositories(
            payload.organization,
            max_repositories=payload.max_repositories,
            include_languages=payload.include_languages,
            include_releases=payload.include_releases,
            include_events=payload.include_events,
            max_releases_per_repository=payload.max_releases_per_repository,
            max_events=payload.max_events,
            language_concurrency=settings.github_language_concurrency,
            timeout_seconds=settings.collector_timeout_seconds,
            api_version=settings.github_api_version,
            token=settings.github_token,
        )
    except CollectorError as exc:
        finish_collector_run(run, status="failed", error_message=str(exc))
        session.commit()
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc
    except Exception as exc:
        finish_collector_run(run, status="failed", error_message=str(exc))
        session.commit()
        raise

    try:
        result = import_github_snapshot(
            session,
            company,
            snapshot,
            recalculate_days=payload.recalculate_days,
        )
        metrics = {
            "complete_snapshot": snapshot.complete_snapshot,
            "pages_loaded": snapshot.pages_loaded,
            "languages_loaded": snapshot.languages_loaded,
            "languages_failed": snapshot.languages_failed,
            "releases_loaded": snapshot.releases_loaded,
            "release_requests_failed": snapshot.release_requests_failed,
            "activities_loaded": snapshot.activities_loaded,
            "activity_requests_failed": snapshot.activity_requests_failed,
            "received": result.received,
            "imported": result.imported,
            "duplicates": result.duplicates,
            "releases_imported": result.releases_imported,
            "release_duplicates": result.release_duplicates,
            "activities_imported": result.activities_imported,
            "activity_duplicates": result.activity_duplicates,
            "unavailable": result.unavailable,
            "reappeared": result.reappeared,
            "events_created": result.events_created,
            "signals_created": result.signals_created,
            "hypotheses_created": result.hypotheses_created,
        }
        finish_collector_run(run, status="succeeded", metrics=metrics)
        session.commit()
    except Exception as exc:
        session.rollback()
        failed_run = session.get(CollectorRun, run.id)
        if failed_run is not None:
            finish_collector_run(failed_run, status="failed", error_message=str(exc))
            session.commit()
        raise

    return GitHubCollectResponse(
        collector_run_id=run.id,
        company_id=company.id,
        organization=snapshot.organization,
        source_url=snapshot.source.url,
        collected_at=snapshot.collected_at,
        repositories=result.repositories,
        **metrics,
    )


@router.post("/{company_id}/collectors/web-feed", response_model=WebFeedCollectResponse)
async def collect_company_web_feed(
    company_id: int,
    payload: WebFeedCollectRequest,
    session: Session = Depends(get_session),
):
    company = _company_or_404(session, company_id)
    settings = get_settings()
    run = start_collector_run(
        session,
        collector="web_feed",
        source_url=payload.feed_url,
        company_id=company.id,
        triggered_by="api",
        parameters=payload.model_dump(),
    )
    session.commit()
    try:
        snapshot = await collect_web_feed(
            payload.feed_url,
            source_kind=payload.source_kind,
            max_entries=payload.max_entries,
            timeout_seconds=settings.collector_timeout_seconds,
            max_response_bytes=settings.web_feed_max_response_bytes,
        )
    except ValueError as exc:
        finish_collector_run(run, status="failed", error_message=str(exc))
        session.commit()
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc)) from exc
    except CollectorError as exc:
        finish_collector_run(run, status="failed", error_message=str(exc))
        session.commit()
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc
    except Exception as exc:
        finish_collector_run(run, status="failed", error_message=str(exc))
        session.commit()
        raise

    try:
        result = import_web_feed(
            session,
            company,
            snapshot,
            recalculate_days=payload.recalculate_days,
        )
        metrics = {
            "feed_format": snapshot.feed_format,
            "truncated": snapshot.truncated,
            "received": result.received,
            "imported": result.imported,
            "duplicates": result.duplicates,
            "events_created": result.events_created,
            "signals_created": result.signals_created,
            "hypotheses_created": result.hypotheses_created,
        }
        finish_collector_run(run, status="succeeded", metrics=metrics)
        session.commit()
    except Exception as exc:
        session.rollback()
        failed_run = session.get(CollectorRun, run.id)
        if failed_run is not None:
            finish_collector_run(failed_run, status="failed", error_message=str(exc))
            session.commit()
        raise

    return WebFeedCollectResponse(
        collector_run_id=run.id,
        company_id=company.id,
        source_kind=snapshot.source_kind,
        feed_url=snapshot.feed_url,
        platform=snapshot.platform,
        site_url=snapshot.site_url,
        feed_format=snapshot.feed_format,
        collected_at=snapshot.collected_at,
        truncated=snapshot.truncated,
        received=result.received,
        imported=result.imported,
        duplicates=result.duplicates,
        events_created=result.events_created,
        signals_created=result.signals_created,
        hypotheses_created=result.hypotheses_created,
        publications=result.publications,
    )


@router.get(
    "/{company_id}/github/repositories",
    response_model=list[GitHubRepositoryRead],
)
async def get_github_repositories(
    company_id: int,
    repository_status: str | None = Query(
        default=None,
        alias="status",
        pattern="^(active|archived|unavailable)$",
    ),
    limit: int = Query(default=100, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    session: Session = Depends(get_session),
):
    company = _company_or_404(session, company_id)
    statement = (
        select(GitHubRepository)
        .where(GitHubRepository.company_id == company.id)
        .order_by(GitHubRepository.repository_created_at.desc())
        .offset(offset)
        .limit(limit)
    )
    if repository_status:
        statement = statement.where(GitHubRepository.status == repository_status)
    return list(session.scalars(statement))


@router.get(
    "/{company_id}/github/technologies",
    response_model=list[GitHubTechnologyTrend],
)
async def get_github_technologies(
    company_id: int,
    days: int = Query(default=90, ge=7, le=365),
    limit: int = Query(default=20, ge=1, le=100),
    session: Session = Depends(get_session),
):
    company = _company_or_404(session, company_id)
    return github_technology_trends(session, company.id, days=days, limit=limit)


@router.get(
    "/{company_id}/publications",
    response_model=list[WebPublicationDetail],
)
async def get_publications(
    company_id: int,
    source_kind: str | None = Query(
        default=None,
        pattern="^(engineering_blog|official_website)$",
    ),
    limit: int = Query(default=100, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    session: Session = Depends(get_session),
):
    company = _company_or_404(session, company_id)
    statement = (
        select(WebPublication)
        .where(WebPublication.company_id == company.id)
        .options(selectinload(WebPublication.document))
        .order_by(WebPublication.published_at.desc())
        .offset(offset)
        .limit(limit)
    )
    if source_kind:
        statement = statement.where(WebPublication.source_kind == source_kind)
    return list(session.scalars(statement))


@router.get(
    "/{company_id}/publication-topics",
    response_model=list[PublicationTopicTrend],
)
async def get_publication_topics(
    company_id: int,
    days: int = Query(default=90, ge=7, le=365),
    limit: int = Query(default=20, ge=1, le=100),
    source_kind: str | None = Query(
        default=None,
        pattern="^(engineering_blog|official_website)$",
    ),
    session: Session = Depends(get_session),
):
    company = _company_or_404(session, company_id)
    return publication_topic_trends(
        session,
        company.id,
        days=days,
        limit=limit,
        source_kind=source_kind,
    )


@router.get("/{company_id}/vacancies", response_model=list[VacancyRead])
async def get_vacancies(
    company_id: int,
    vacancy_status: str | None = Query(default=None, alias="status", pattern="^(active|closed)$"),
    limit: int = Query(default=100, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    session: Session = Depends(get_session),
):
    company = _company_or_404(session, company_id)
    statement = (
        select(Vacancy)
        .where(Vacancy.company_id == company.id)
        .order_by(Vacancy.published_at.desc())
        .offset(offset)
        .limit(limit)
    )
    if vacancy_status:
        statement = statement.where(Vacancy.status == vacancy_status)
    return list(session.scalars(statement))


@router.get("/{company_id}/events", response_model=list[EventRead])
async def get_events(
    company_id: int,
    event_type: str | None = None,
    limit: int = Query(default=100, ge=1, le=1000),
    session: Session = Depends(get_session),
):
    company = _company_or_404(session, company_id)
    statement = (
        select(Event)
        .where(Event.company_id == company.id)
        .order_by(Event.event_date.desc())
        .limit(limit)
    )
    if event_type:
        statement = statement.where(Event.event_type == event_type)
    return list(session.scalars(statement))


@router.get("/{company_id}/signals", response_model=list[SignalRead])
async def get_signals(company_id: int, session: Session = Depends(get_session)):
    company = _company_or_404(session, company_id)
    signals = session.scalars(
        select(Signal)
        .where(Signal.company_id == company.id)
        .order_by(Signal.confidence.desc(), Signal.change_percent.desc())
    )
    return [signal_read(signal) for signal in signals]


@router.get("/{company_id}/hypotheses", response_model=list[HypothesisRead])
async def get_hypotheses(company_id: int, session: Session = Depends(get_session)):
    company = _company_or_404(session, company_id)
    hypotheses = session.scalars(
        select(Hypothesis)
        .where(Hypothesis.company_id == company.id)
        .options(selectinload(Hypothesis.evidence).selectinload(HypothesisEvidence.signal))
        .order_by(Hypothesis.confidence.desc())
    )
    return [hypothesis_read(item) for item in hypotheses]


@router.get("/{company_id}/hiring", response_model=HiringAnalytics)
async def get_hiring(
    company_id: int,
    days: int = Query(default=30, ge=7, le=365),
    session: Session = Depends(get_session),
):
    company = _company_or_404(session, company_id)
    current, previous, _, _ = period_vacancies(session, company.id, days)
    combined = previous + current
    monthly: Counter[datetime] = Counter()
    for vacancy in combined:
        published = vacancy.published_at
        if published.tzinfo is None:
            published = published.replace(tzinfo=UTC)
        monthly[published.replace(day=1, hour=0, minute=0, second=0, microsecond=0)] += 1
    series = [
        HiringPoint(period_start=month, vacancy_count=count)
        for month, count in sorted(monthly.items())
    ]
    return HiringAnalytics(
        company_id=company.id,
        days=days,
        current_count=len(current),
        previous_count=len(previous),
        change_percent=percentage_change(len(current), len(previous)),
        series=series,
    )


@router.get("/{company_id}/technologies", response_model=list[TechnologyTrend])
async def get_technologies(
    company_id: int,
    days: int = Query(default=30, ge=7, le=365),
    limit: int = Query(default=20, ge=1, le=100),
    session: Session = Depends(get_session),
):
    company = _company_or_404(session, company_id)
    current, previous, _, _ = period_vacancies(session, company.id, days)
    current_counts = Counter(skill for item in current for skill in set(item.skills))
    previous_counts = Counter(skill for item in previous for skill in set(item.skills))
    skills = current_counts.keys() | previous_counts.keys()
    trends = [
        TechnologyTrend(
            skill=skill,
            current_count=current_counts[skill],
            previous_count=previous_counts[skill],
            change_percent=percentage_change(current_counts[skill], previous_counts[skill]),
        )
        for skill in skills
    ]
    return sorted(
        trends,
        key=lambda item: (item.current_count, item.change_percent or 0),
        reverse=True,
    )[:limit]


@router.get("/{company_id}/timeline", response_model=list[TimelineItem])
async def get_timeline(
    company_id: int,
    days: int = Query(default=90, ge=1, le=1095),
    session: Session = Depends(get_session),
):
    company = _company_or_404(session, company_id)
    latest_event = session.scalar(
        select(func.max(Event.event_date)).where(Event.company_id == company.id)
    )
    end = latest_event or datetime.now(UTC)
    if end.tzinfo is None:
        end = end.replace(tzinfo=UTC)
    start = end - timedelta(days=days)
    events = session.scalars(
        select(Event).where(
            Event.company_id == company.id,
            Event.event_date >= start,
            Event.event_type.notin_(
                (
                    "github_activity",
                    "github_fork",
                    "github_issue_activity",
                    "github_pull_request",
                    "github_push",
                    "github_release_activity",
                    "github_watch",
                )
            ),
        )
    )
    signals = session.scalars(select(Signal).where(Signal.company_id == company.id))
    hypotheses = session.scalars(select(Hypothesis).where(Hypothesis.company_id == company.id))
    event_titles = {
        "job_opening": "New vacancy",
        "job_closing": "Vacancy closed",
        "job_reopening": "Vacancy reopened",
        "repository_created": "New repository",
        "repository_archived": "Repository archived",
        "repository_unavailable": "Repository unavailable",
        "repository_reappeared": "Repository reappeared",
        "github_create": "GitHub resource created",
        "github_release": "New GitHub release",
        "engineering_blog_publication": "New engineering blog post",
        "official_website_publication": "New official publication",
    }
    items = [
        TimelineItem(
            kind="fact",
            occurred_at=item.event_date,
            title=(
                f"{event_titles.get(item.event_type, item.event_type.replace('_', ' ').title())}: "
                f"{item.properties.get('title', 'Unknown role')}"
            ),
            description=item.properties.get("location"),
            confidence=item.confidence,
            reference_id=item.id,
        )
        for item in events
    ]
    items.extend(
        TimelineItem(
            kind="signal",
            occurred_at=item.period_end,
            title=item.signal_type.replace("_", " ").title(),
            description=item.metadata_json.get("fact"),
            confidence=item.confidence,
            reference_id=item.id,
        )
        for item in signals
    )
    items.extend(
        TimelineItem(
            kind="hypothesis",
            occurred_at=item.period_end,
            title=item.title,
            description=item.description,
            confidence=item.confidence,
            reference_id=item.id,
        )
        for item in hypotheses
    )
    return sorted(items, key=lambda item: item.occurred_at, reverse=True)

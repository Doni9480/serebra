from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from backend.collectors.devkg import (
    DEVKG_CHANNEL,
    DEVKG_PREVIEW_URL,
    CollectorError,
    collect_devkg,
)
from backend.core.config import get_settings
from backend.db.base import get_session
from backend.db.models import CollectorRun, Company, ExchangeRate, Vacancy
from backend.schemas.market import (
    CollectorRunRead,
    DevKGCollectRequest,
    DevKGCollectResponse,
    DevKGVacancyPreview,
    ExchangeRateCreate,
    ExchangeRateRead,
    MarketSalaryRead,
    MarketSummaryRead,
    MarketVacancyRead,
)
from backend.services.collector_runs import finish_collector_run, start_collector_run
from backend.services.market_analytics import market_summary, salary_analytics
from backend.services.market_ingestion import MarketImportResult, import_devkg_market_snapshot

router = APIRouter(tags=["market"])


def _preview(item) -> DevKGVacancyPreview:
    vacancy = item.vacancy
    external_id = vacancy.external_id or ""
    return DevKGVacancyPreview(
        external_id=external_id,
        company_name=item.company_name,
        title=vacancy.title,
        location=vacancy.location,
        country=vacancy.country,
        salary_from=vacancy.salary_from,
        salary_to=vacancy.salary_to,
        currency=vacancy.currency,
        remote_type=vacancy.remote_type,
        published_at=vacancy.published_at,
        telegram_url=vacancy.url,
        details_url=vacancy.details_url or f"https://devkg.com/tg/{external_id}",
    )


@router.post("/collectors/devkg", response_model=DevKGCollectResponse)
async def collect_devkg_vacancies(
    payload: DevKGCollectRequest,
    session: Session = Depends(get_session),
):
    settings = get_settings()
    run = start_collector_run(
        session,
        collector="devkg",
        source_url=DEVKG_PREVIEW_URL,
        triggered_by="api",
        parameters=payload.model_dump(),
    )
    session.commit()
    try:
        snapshot = await collect_devkg(
            pages=payload.pages,
            limit=payload.limit,
            timeout_seconds=settings.collector_timeout_seconds,
            include_details=payload.include_details,
            detail_concurrency=settings.devkg_detail_concurrency,
            before_message_id=payload.before_message_id,
        )
    except CollectorError as exc:
        finish_collector_run(run, status="failed", error_message=str(exc))
        session.commit()
        raise HTTPException(status_code=status.HTTP_502_BAD_GATEWAY, detail=str(exc)) from exc
    except Exception as exc:
        finish_collector_run(run, status="failed", error_message=str(exc))
        session.commit()
        raise

    result = MarketImportResult(
        received=len(snapshot.vacancies),
        companies_touched=0,
        companies_created=0,
        imported=0,
        duplicates=0,
        events_created=0,
    )
    try:
        if payload.persist:
            result = import_devkg_market_snapshot(
                session,
                snapshot,
                recalculate_days=payload.recalculate_days,
            )
        finish_collector_run(
            run,
            status="succeeded",
            metrics={
                "messages_scanned": snapshot.messages_scanned,
                "vacancies_found": len(snapshot.vacancies),
                "details_loaded": snapshot.details_loaded,
                "details_failed": snapshot.details_failed,
                "next_before_message_id": snapshot.next_before_message_id,
                "reached_history_end": snapshot.reached_history_end,
                **result.__dict__,
            },
        )
        session.commit()
    except Exception as exc:
        session.rollback()
        failed_run = session.get(CollectorRun, run.id)
        if failed_run is not None:
            finish_collector_run(failed_run, status="failed", error_message=str(exc))
            session.commit()
        raise

    return DevKGCollectResponse(
        collector_run_id=run.id,
        channel=f"@{DEVKG_CHANNEL}",
        source_url=snapshot.source.url,
        collected_at=snapshot.collected_at,
        messages_scanned=snapshot.messages_scanned,
        vacancies_found=len(snapshot.vacancies),
        details_loaded=snapshot.details_loaded,
        details_failed=snapshot.details_failed,
        next_before_message_id=snapshot.next_before_message_id,
        reached_history_end=snapshot.reached_history_end,
        companies_touched=result.companies_touched,
        companies_created=result.companies_created,
        imported=result.imported,
        duplicates=result.duplicates,
        events_created=result.events_created,
        persisted=payload.persist,
        vacancies=[_preview(item) for item in snapshot.vacancies],
    )


@router.get("/market/vacancies", response_model=list[MarketVacancyRead])
async def get_market_vacancies(
    search: str | None = Query(default=None, max_length=200),
    vacancy_status: str | None = Query(
        default="active", alias="status", pattern="^(active|closed)$"
    ),
    limit: int = Query(default=100, ge=1, le=1000),
    offset: int = Query(default=0, ge=0),
    session: Session = Depends(get_session),
):
    statement = (
        select(Vacancy, Company.name)
        .join(Company, Vacancy.company_id == Company.id)
        .order_by(Vacancy.published_at.desc())
        .offset(offset)
        .limit(limit)
    )
    if vacancy_status:
        statement = statement.where(Vacancy.status == vacancy_status)
    if search:
        statement = statement.where(
            or_(
                Vacancy.title.ilike(f"%{search}%"),
                Vacancy.normalized_title.ilike(f"%{search}%"),
                Company.name.ilike(f"%{search}%"),
            )
        )
    return [
        MarketVacancyRead(
            id=vacancy.id,
            company_id=vacancy.company_id,
            company_name=company_name,
            title=vacancy.title,
            normalized_title=vacancy.normalized_title,
            location=vacancy.location,
            country=vacancy.country,
            salary_from=vacancy.salary_from,
            salary_to=vacancy.salary_to,
            currency=vacancy.currency,
            skills=vacancy.skills,
            seniority=vacancy.seniority,
            department=vacancy.department,
            remote_type=vacancy.remote_type,
            source_url=vacancy.source_url,
            details_url=vacancy.details_url,
            published_at=vacancy.published_at,
            status=vacancy.status,
        )
        for vacancy, company_name in session.execute(statement)
    ]


@router.get("/market/summary", response_model=MarketSummaryRead)
async def get_market_summary(
    days: int = Query(default=30, ge=7, le=365),
    limit: int = Query(default=10, ge=1, le=100),
    session: Session = Depends(get_session),
):
    return market_summary(session, days=days, limit=limit)


@router.get("/market/salaries", response_model=MarketSalaryRead)
async def get_market_salaries(
    days: int = Query(default=90, ge=7, le=1095),
    limit: int = Query(default=10, ge=1, le=100),
    currency: str | None = Query(default=None, pattern="^[A-Za-z]{3}$"),
    target_currency: str | None = Query(default=None, pattern="^[A-Za-z]{3}$"),
    session: Session = Depends(get_session),
):
    return salary_analytics(
        session,
        days=days,
        limit=limit,
        currency=currency,
        target_currency=target_currency,
    )


@router.post(
    "/exchange-rates",
    response_model=ExchangeRateRead,
    status_code=status.HTTP_201_CREATED,
)
async def create_exchange_rate(
    payload: ExchangeRateCreate,
    session: Session = Depends(get_session),
):
    exchange_rate = ExchangeRate(**payload.model_dump())
    session.add(exchange_rate)
    try:
        session.commit()
    except IntegrityError as exc:
        session.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Exchange rate already exists for this pair, date, and source",
        ) from exc
    session.refresh(exchange_rate)
    return exchange_rate


@router.get("/exchange-rates", response_model=list[ExchangeRateRead])
async def get_exchange_rates(
    base_currency: str | None = Query(default=None, pattern="^[A-Za-z]{3}$"),
    quote_currency: str | None = Query(default=None, pattern="^[A-Za-z]{3}$"),
    effective_before: datetime | None = None,
    limit: int = Query(default=100, ge=1, le=1000),
    session: Session = Depends(get_session),
):
    statement = select(ExchangeRate).order_by(
        ExchangeRate.effective_at.desc(),
        ExchangeRate.id.desc(),
    )
    if base_currency:
        statement = statement.where(ExchangeRate.base_currency == base_currency.upper())
    if quote_currency:
        statement = statement.where(ExchangeRate.quote_currency == quote_currency.upper())
    if effective_before:
        statement = statement.where(ExchangeRate.effective_at <= effective_before)
    return list(session.scalars(statement.limit(limit)))


@router.get("/collector-runs", response_model=list[CollectorRunRead])
async def get_collector_runs(
    collector: str | None = Query(default=None, max_length=80),
    run_status: str | None = Query(
        default=None,
        alias="status",
        pattern="^(running|succeeded|failed)$",
    ),
    limit: int = Query(default=50, ge=1, le=500),
    session: Session = Depends(get_session),
):
    statement = select(CollectorRun).order_by(CollectorRun.started_at.desc()).limit(limit)
    if collector:
        statement = statement.where(CollectorRun.collector == collector)
    if run_status:
        statement = statement.where(CollectorRun.status == run_status)
    return list(session.scalars(statement))


@router.get("/collector-runs/{run_id}", response_model=CollectorRunRead)
async def get_collector_run(
    run_id: int,
    session: Session = Depends(get_session),
):
    run = session.get(CollectorRun, run_id)
    if run is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Collector run not found")
    return run

from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from decimal import ROUND_HALF_UP, Decimal

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from backend.db.models import Company, ExchangeRate, Vacancy
from backend.services.intelligence import percentage_change


@dataclass(frozen=True)
class MarketTrendValue:
    name: str
    current_count: int
    previous_count: int
    change_percent: float | None


@dataclass(frozen=True)
class MarketSummary:
    days: int
    period_start: datetime
    period_end: datetime
    previous_period_start: datetime
    current_count: int
    previous_count: int
    change_percent: float | None
    active_vacancies: int
    companies: int
    roles: list[MarketTrendValue]
    skills: list[MarketTrendValue]
    companies_by_hiring: list[MarketTrendValue]
    countries: list[MarketTrendValue]
    remote_types: dict[str, int]


@dataclass(frozen=True)
class SalaryRole:
    name: str
    sample_count: int
    median: Decimal


@dataclass(frozen=True)
class SalaryCurrency:
    currency: str
    sample_count: int
    minimum: Decimal
    percentile_25: Decimal
    median: Decimal
    average: Decimal
    percentile_75: Decimal
    maximum: Decimal
    roles: list[SalaryRole]


@dataclass(frozen=True)
class AppliedExchangeRate:
    from_currency: str
    to_currency: str
    rate: Decimal
    effective_at: datetime
    source: str
    source_url: str | None
    inverse: bool


@dataclass(frozen=True)
class SalaryAnalytics:
    days: int
    period_start: datetime
    period_end: datetime
    vacancies_in_period: int
    vacancies_with_salary: int
    coverage_percent: float
    currencies: list[SalaryCurrency]
    target_currency: str | None
    normalized_sample_count: int
    normalized_coverage_percent: float
    normalized: SalaryCurrency | None
    exchange_rates: list[AppliedExchangeRate]
    excluded_currencies: list[str]


def _aware(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def _counter(vacancies: list[Vacancy], getter: Callable[[Vacancy], list[str]]) -> Counter[str]:
    result: Counter[str] = Counter()
    for vacancy in vacancies:
        result.update(set(value for value in getter(vacancy) if value))
    return result


def _trends(
    current: list[Vacancy],
    previous: list[Vacancy],
    getter: Callable[[Vacancy], list[str]],
    *,
    limit: int,
) -> list[MarketTrendValue]:
    current_counts = _counter(current, getter)
    previous_counts = _counter(previous, getter)
    names = current_counts.keys() | previous_counts.keys()
    values = [
        MarketTrendValue(
            name=name,
            current_count=current_counts[name],
            previous_count=previous_counts[name],
            change_percent=percentage_change(current_counts[name], previous_counts[name]),
        )
        for name in names
    ]
    return sorted(
        values,
        key=lambda item: (item.current_count, item.change_percent or 0, item.name.casefold()),
        reverse=True,
    )[:limit]


def _period(vacancies: list[Vacancy], days: int) -> tuple[list[Vacancy], datetime, datetime]:
    period_end = (
        max(_aware(item.published_at) for item in vacancies) if vacancies else datetime.now(UTC)
    )
    period_start = period_end - timedelta(days=days)
    current = [item for item in vacancies if period_start < _aware(item.published_at) <= period_end]
    return current, period_start, period_end


def market_summary(session: Session, *, days: int, limit: int) -> MarketSummary:
    vacancies = list(session.scalars(select(Vacancy).order_by(Vacancy.published_at, Vacancy.id)))
    current, period_start, period_end = _period(vacancies, days)
    previous_period_start = period_start - timedelta(days=days)
    previous = [
        item
        for item in vacancies
        if previous_period_start < _aware(item.published_at) <= period_start
    ]

    company_names = dict(session.execute(select(Company.id, Company.name)).tuples().all())
    active_vacancies = session.scalar(
        select(func.count()).select_from(Vacancy).where(Vacancy.status == "active")
    )
    companies = session.scalar(select(func.count()).select_from(Company))
    remote_types = _counter(current, lambda item: [item.remote_type or "Unknown"])

    return MarketSummary(
        days=days,
        period_start=period_start,
        period_end=period_end,
        previous_period_start=previous_period_start,
        current_count=len(current),
        previous_count=len(previous),
        change_percent=percentage_change(len(current), len(previous)),
        active_vacancies=active_vacancies or 0,
        companies=companies or 0,
        roles=_trends(current, previous, lambda item: [item.normalized_title], limit=limit),
        skills=_trends(current, previous, lambda item: item.skills, limit=limit),
        companies_by_hiring=_trends(
            current,
            previous,
            lambda item: [company_names.get(item.company_id, f"Company {item.company_id}")],
            limit=limit,
        ),
        countries=_trends(current, previous, lambda item: [item.country or "Unknown"], limit=limit),
        remote_types=dict(sorted(remote_types.items())),
    )


def _money(value: Decimal) -> Decimal:
    return value.quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)


def _percentile(values: list[Decimal], percentile: Decimal) -> Decimal:
    ordered = sorted(values)
    if len(ordered) == 1:
        return _money(ordered[0])
    position = Decimal(len(ordered) - 1) * percentile
    lower = int(position)
    upper = min(lower + 1, len(ordered) - 1)
    fraction = position - lower
    return _money(ordered[lower] + (ordered[upper] - ordered[lower]) * fraction)


def _salary_midpoint(vacancy: Vacancy) -> Decimal | None:
    lower = vacancy.salary_from
    upper = vacancy.salary_to
    if lower is not None and upper is not None:
        return (lower + upper) / 2
    return lower if lower is not None else upper


def _salary_currency(
    currency: str,
    samples: list[tuple[Vacancy, Decimal]],
    *,
    limit: int,
) -> SalaryCurrency:
    values = [value for _, value in samples]
    role_values: dict[str, list[Decimal]] = {}
    for vacancy, value in samples:
        role_values.setdefault(vacancy.normalized_title, []).append(value)
    roles = [
        SalaryRole(
            name=name,
            sample_count=len(role_samples),
            median=_percentile(role_samples, Decimal("0.5")),
        )
        for name, role_samples in role_values.items()
    ]
    roles.sort(key=lambda item: (item.sample_count, item.median), reverse=True)
    return SalaryCurrency(
        currency=currency,
        sample_count=len(values),
        minimum=_money(min(values)),
        percentile_25=_percentile(values, Decimal("0.25")),
        median=_percentile(values, Decimal("0.5")),
        average=_money(sum(values, Decimal()) / len(values)),
        percentile_75=_percentile(values, Decimal("0.75")),
        maximum=_money(max(values)),
        roles=roles[:limit],
    )


def _exchange_rate(
    session: Session,
    *,
    from_currency: str,
    to_currency: str,
    effective_at: datetime,
) -> AppliedExchangeRate | None:
    rate = session.scalar(
        select(ExchangeRate)
        .where(
            ExchangeRate.effective_at <= effective_at,
            or_(
                and_(
                    ExchangeRate.base_currency == from_currency,
                    ExchangeRate.quote_currency == to_currency,
                ),
                and_(
                    ExchangeRate.base_currency == to_currency,
                    ExchangeRate.quote_currency == from_currency,
                ),
            ),
        )
        .order_by(ExchangeRate.effective_at.desc(), ExchangeRate.id.desc())
    )
    if rate is None:
        return None
    inverse = rate.base_currency != from_currency
    factor = Decimal(1) / rate.rate if inverse else rate.rate
    return AppliedExchangeRate(
        from_currency=from_currency,
        to_currency=to_currency,
        rate=factor,
        effective_at=rate.effective_at,
        source=rate.source,
        source_url=rate.source_url,
        inverse=inverse,
    )


def salary_analytics(
    session: Session,
    *,
    days: int,
    limit: int,
    currency: str | None = None,
    target_currency: str | None = None,
) -> SalaryAnalytics:
    vacancies = list(session.scalars(select(Vacancy).order_by(Vacancy.published_at, Vacancy.id)))
    current, period_start, period_end = _period(vacancies, days)
    requested_currency = currency.upper() if currency else None
    normalized_target = target_currency.upper() if target_currency else None
    samples: dict[str, list[tuple[Vacancy, Decimal]]] = {}
    vacancies_with_salary = 0
    for vacancy in current:
        midpoint = _salary_midpoint(vacancy)
        if midpoint is None or not vacancy.currency:
            continue
        vacancies_with_salary += 1
        normalized_currency = vacancy.currency.upper()
        if requested_currency and normalized_currency != requested_currency:
            continue
        samples.setdefault(normalized_currency, []).append((vacancy, midpoint))

    currencies = [
        _salary_currency(code, currency_samples, limit=limit)
        for code, currency_samples in samples.items()
    ]
    currencies.sort(key=lambda item: (item.sample_count, item.currency), reverse=True)

    normalized_samples: list[tuple[Vacancy, Decimal]] = []
    applied_rates: list[AppliedExchangeRate] = []
    excluded_currencies: list[str] = []
    if normalized_target:
        for code, currency_samples in samples.items():
            if code == normalized_target:
                normalized_samples.extend(currency_samples)
                continue
            applied = _exchange_rate(
                session,
                from_currency=code,
                to_currency=normalized_target,
                effective_at=period_end,
            )
            if applied is None:
                excluded_currencies.append(code)
                continue
            applied_rates.append(applied)
            normalized_samples.extend(
                (vacancy, value * applied.rate) for vacancy, value in currency_samples
            )
    normalized = (
        _salary_currency(normalized_target, normalized_samples, limit=limit)
        if normalized_target and normalized_samples
        else None
    )
    coverage = round(vacancies_with_salary / len(current) * 100, 2) if current else 0.0
    normalized_coverage = (
        round(len(normalized_samples) / vacancies_with_salary * 100, 2)
        if vacancies_with_salary
        else 0.0
    )
    return SalaryAnalytics(
        days=days,
        period_start=period_start,
        period_end=period_end,
        vacancies_in_period=len(current),
        vacancies_with_salary=vacancies_with_salary,
        coverage_percent=coverage,
        currencies=currencies,
        target_currency=normalized_target,
        normalized_sample_count=len(normalized_samples),
        normalized_coverage_percent=normalized_coverage,
        normalized=normalized,
        exchange_rates=applied_rates,
        excluded_currencies=sorted(excluded_currencies),
    )

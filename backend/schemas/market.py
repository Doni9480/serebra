from datetime import UTC, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class DevKGCollectRequest(BaseModel):
    pages: int = Field(default=1, ge=1, le=20)
    limit: int = Field(default=100, ge=1, le=1000)
    recalculate_days: int = Field(default=30, ge=7, le=365)
    persist: bool = True
    include_details: bool = True
    before_message_id: int | None = Field(default=None, gt=0)


class DevKGVacancyPreview(BaseModel):
    external_id: str
    company_name: str
    title: str
    location: str | None
    country: str | None
    salary_from: Decimal | None
    salary_to: Decimal | None
    currency: str | None
    remote_type: str | None
    published_at: datetime
    telegram_url: str
    details_url: str


class DevKGCollectResponse(BaseModel):
    collector_run_id: int
    channel: str
    source_url: str
    collected_at: datetime
    messages_scanned: int
    vacancies_found: int
    details_loaded: int
    details_failed: int
    next_before_message_id: int | None
    reached_history_end: bool
    companies_touched: int
    companies_created: int
    imported: int
    duplicates: int
    events_created: int
    persisted: bool
    vacancies: list[DevKGVacancyPreview]


class MarketVacancyRead(BaseModel):
    id: int
    company_id: int
    company_name: str
    title: str
    normalized_title: str
    location: str | None
    country: str | None
    salary_from: Decimal | None
    salary_to: Decimal | None
    currency: str | None
    skills: list[str]
    seniority: str | None
    department: str | None
    remote_type: str | None
    source_url: str
    details_url: str | None
    published_at: datetime
    status: str


class MarketTrendRead(BaseModel):
    name: str
    current_count: int
    previous_count: int
    change_percent: float | None


class MarketSummaryRead(BaseModel):
    days: int
    period_start: datetime
    period_end: datetime
    previous_period_start: datetime
    current_count: int
    previous_count: int
    change_percent: float | None
    active_vacancies: int
    companies: int
    roles: list[MarketTrendRead]
    skills: list[MarketTrendRead]
    companies_by_hiring: list[MarketTrendRead]
    countries: list[MarketTrendRead]
    remote_types: dict[str, int]


class SalaryRoleRead(BaseModel):
    name: str
    sample_count: int
    median: Decimal


class SalaryCurrencyRead(BaseModel):
    currency: str
    sample_count: int
    minimum: Decimal
    percentile_25: Decimal
    median: Decimal
    average: Decimal
    percentile_75: Decimal
    maximum: Decimal
    roles: list[SalaryRoleRead]


class AppliedExchangeRateRead(BaseModel):
    from_currency: str
    to_currency: str
    rate: Decimal
    effective_at: datetime
    source: str
    source_url: str | None
    inverse: bool


class MarketSalaryRead(BaseModel):
    days: int
    period_start: datetime
    period_end: datetime
    vacancies_in_period: int
    vacancies_with_salary: int
    coverage_percent: float
    currencies: list[SalaryCurrencyRead]
    target_currency: str | None
    normalized_sample_count: int
    normalized_coverage_percent: float
    normalized: SalaryCurrencyRead | None
    exchange_rates: list[AppliedExchangeRateRead]
    excluded_currencies: list[str]


class ExchangeRateCreate(BaseModel):
    base_currency: str = Field(min_length=3, max_length=3, pattern="^[A-Za-z]{3}$")
    quote_currency: str = Field(min_length=3, max_length=3, pattern="^[A-Za-z]{3}$")
    rate: Decimal = Field(gt=0)
    effective_at: datetime
    source: str = Field(min_length=1, max_length=160)
    source_url: str | None = Field(default=None, max_length=1000)

    @field_validator("base_currency", "quote_currency")
    @classmethod
    def uppercase_currency(cls, value: str) -> str:
        return value.upper()

    @field_validator("effective_at")
    @classmethod
    def aware_effective_at(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)

    @model_validator(mode="after")
    def currencies_must_differ(self):
        if self.base_currency == self.quote_currency:
            raise ValueError("base_currency and quote_currency must differ")
        return self


class ExchangeRateRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    base_currency: str
    quote_currency: str
    rate: Decimal
    effective_at: datetime
    source: str
    source_url: str | None
    created_at: datetime


class CollectorRunRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    collector: str
    source_url: str | None
    company_id: int | None
    status: str
    triggered_by: str
    started_at: datetime
    finished_at: datetime | None
    duration_ms: int | None
    parameters: dict
    metrics: dict
    error_message: str | None

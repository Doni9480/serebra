from datetime import UTC, datetime
from decimal import Decimal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class SourceInput(BaseModel):
    platform: str = Field(default="manual", min_length=1, max_length=100)
    url: str = Field(default="manual://vacancies", min_length=1, max_length=1000)


class VacancyInput(BaseModel):
    external_id: str | None = Field(default=None, max_length=255)
    title: str = Field(min_length=1, max_length=500)
    description: str = ""
    url: str = Field(min_length=1, max_length=1000)
    details_url: str | None = Field(default=None, max_length=1000)
    location: str | None = Field(default=None, max_length=255)
    country: str | None = Field(default=None, max_length=120)
    salary_from: Decimal | None = Field(default=None, ge=0)
    salary_to: Decimal | None = Field(default=None, ge=0)
    currency: str | None = Field(default=None, min_length=3, max_length=3)
    skills: list[str] | None = None
    normalized_title: str | None = Field(default=None, max_length=200)
    seniority: str | None = Field(default=None, max_length=40)
    experience: str | None = Field(default=None, max_length=120)
    department: str | None = Field(default=None, max_length=100)
    employment_type: str | None = Field(default=None, max_length=40)
    remote_type: str | None = Field(default=None, max_length=40)
    published_at: datetime

    @field_validator("published_at")
    @classmethod
    def require_timezone(cls, value: datetime) -> datetime:
        if value.tzinfo is None:
            return value.replace(tzinfo=UTC)
        return value.astimezone(UTC)

    @field_validator("currency")
    @classmethod
    def uppercase_currency(cls, value: str | None) -> str | None:
        return value.upper() if value else None

    @model_validator(mode="after")
    def salary_range_is_valid(self):
        if (
            self.salary_from is not None
            and self.salary_to is not None
            and self.salary_from > self.salary_to
        ):
            raise ValueError("salary_from must be less than or equal to salary_to")
        return self


class VacancyImportRequest(BaseModel):
    source: SourceInput = Field(default_factory=SourceInput)
    vacancies: list[VacancyInput] = Field(min_length=1, max_length=5000)
    recalculate_days: int = Field(default=30, ge=7, le=365)


class VacancyImportResponse(BaseModel):
    company_id: int
    received: int
    imported: int
    duplicates: int
    closed: int
    reopened: int
    events_created: int
    signals_created: int
    hypotheses_created: int


class VacancyRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    company_id: int
    title: str
    normalized_title: str
    location: str | None
    country: str | None
    skills: list[str]
    seniority: str | None
    department: str | None
    remote_type: str | None
    source_url: str
    details_url: str | None
    published_at: datetime
    status: str
    first_seen_at: datetime
    last_seen_at: datetime
    closed_at: datetime | None


class GreenhouseCollectRequest(BaseModel):
    board_token: str = Field(
        min_length=1,
        max_length=120,
        pattern=r"^[A-Za-z0-9_-]+$",
        description="Token from the public Greenhouse job board URL",
    )
    recalculate_days: int = Field(default=30, ge=7, le=365)


class GreenhouseCollectResponse(VacancyImportResponse):
    collector_run_id: int
    platform: str
    board_token: str
    source_url: str
    collected_at: datetime

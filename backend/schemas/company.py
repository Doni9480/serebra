from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


class CompanyCreate(BaseModel):
    name: str = Field(min_length=1, max_length=200)
    domain: str | None = Field(default=None, max_length=255)
    description: str | None = None
    industry: str | None = Field(default=None, max_length=120)
    country: str | None = Field(default=None, max_length=120)

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        return " ".join(value.split())

    @field_validator("domain")
    @classmethod
    def normalize_domain(cls, value: str | None) -> str | None:
        if value is None:
            return None
        return value.lower().removeprefix("https://").removeprefix("http://").rstrip("/")


class CompanyRead(CompanyCreate):
    model_config = ConfigDict(from_attributes=True)

    id: int
    created_at: datetime
    updated_at: datetime


class CompanySummary(CompanyRead):
    vacancy_count: int = 0
    open_vacancy_count: int = 0
    closed_vacancy_count: int = 0
    signal_count: int = 0
    hypothesis_count: int = 0
    github_repository_count: int = 0
    publication_count: int = 0


class CompanyDuplicateCandidate(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    name: str
    domain: str | None
    vacancy_count: int
    github_repository_count: int
    publication_count: int = 0


class CompanyDuplicateGroup(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    identity_key: str
    canonical_company_id: int
    companies: list[CompanyDuplicateCandidate]


class CompanyConsolidationRequest(BaseModel):
    apply: bool = False
    recalculate_days: int = Field(default=90, ge=7, le=365)


class CompanyConsolidationRead(BaseModel):
    applied: bool
    groups_found: int
    groups_merged: int
    companies_merged: int
    sources_moved: int
    documents_moved: int
    duplicate_documents_removed: int
    duplicate_vacancies_removed: int
    duplicate_events_removed: int
    redirects_created: int
    groups: list[CompanyDuplicateGroup]

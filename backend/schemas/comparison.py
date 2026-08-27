from datetime import datetime

from pydantic import BaseModel


class ComparisonMetricRead(BaseModel):
    current_count: int
    previous_count: int
    change_percent: float | None


class ComparisonTechnologyRead(BaseModel):
    name: str
    current_vacancies: int
    previous_vacancies: int
    current_repositories: int
    previous_repositories: int
    current_count: int
    previous_count: int
    change_percent: float | None


class ComparisonInsightRead(BaseModel):
    type: str
    title: str
    confidence: float
    change_percent: float | None = None


class CompanyComparisonItemRead(BaseModel):
    company_id: int
    name: str
    domain: str | None
    industry: str | None
    country: str | None
    hiring: ComparisonMetricRead
    github_repositories: ComparisonMetricRead
    github_releases: ComparisonMetricRead
    github_push_activity: ComparisonMetricRead
    ai_activity: ComparisonMetricRead
    technologies: list[ComparisonTechnologyRead]
    strongest_signal: ComparisonInsightRead | None
    strongest_hypothesis: ComparisonInsightRead | None


class CompanyComparisonRead(BaseModel):
    days: int
    previous_period_start: datetime
    period_start: datetime
    period_end: datetime
    companies: list[CompanyComparisonItemRead]

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator


class GitHubCollectRequest(BaseModel):
    organization: str = Field(
        min_length=1,
        max_length=100,
        pattern=r"^[A-Za-z0-9](?:[A-Za-z0-9-]*[A-Za-z0-9])?$",
    )
    max_repositories: int = Field(default=500, ge=1, le=5000)
    include_languages: bool = True
    include_releases: bool = True
    include_events: bool = True
    max_releases_per_repository: int = Field(default=20, ge=1, le=100)
    max_events: int = Field(default=100, ge=1, le=100)
    recalculate_days: int = Field(default=90, ge=7, le=365)

    @field_validator("organization")
    @classmethod
    def normalize_organization(cls, value: str) -> str:
        return value.lower()


class GitHubRepositoryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    company_id: int
    github_id: int
    organization: str
    name: str
    full_name: str
    description: str | None
    html_url: str
    default_branch: str | None
    primary_language: str | None
    languages: dict[str, int]
    topics: list[str]
    stars: int
    forks: int
    open_issues: int
    is_fork: bool
    is_archived: bool
    license_spdx: str | None
    repository_created_at: datetime
    repository_updated_at: datetime
    pushed_at: datetime | None
    first_seen_at: datetime
    last_seen_at: datetime
    status: str


class GitHubCollectResponse(BaseModel):
    collector_run_id: int
    company_id: int
    organization: str
    source_url: str
    collected_at: datetime
    complete_snapshot: bool
    pages_loaded: int
    languages_loaded: int
    languages_failed: int
    releases_loaded: int
    release_requests_failed: int
    activities_loaded: int
    activity_requests_failed: int
    received: int
    imported: int
    duplicates: int
    releases_imported: int
    release_duplicates: int
    activities_imported: int
    activity_duplicates: int
    unavailable: int
    reappeared: int
    events_created: int
    signals_created: int
    hypotheses_created: int
    repositories: list[GitHubRepositoryRead]


class GitHubTechnologyTrend(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    language: str
    current_count: int
    previous_count: int
    change_percent: float | None
    repository_ids: list[int]
    source_urls: list[str]


class GitHubRawPreview(BaseModel):
    github_id: int
    full_name: str
    raw: dict[str, Any]

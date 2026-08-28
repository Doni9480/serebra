from datetime import datetime
from typing import Literal
from urllib.parse import urlparse

from pydantic import BaseModel, ConfigDict, Field, field_validator


class WebFeedCollectRequest(BaseModel):
    feed_url: str = Field(min_length=8, max_length=1000)
    source_kind: Literal["engineering_blog", "official_website"]
    max_entries: int = Field(default=200, ge=1, le=1000)
    recalculate_days: int = Field(default=90, ge=7, le=365)

    @field_validator("feed_url")
    @classmethod
    def validate_feed_url(cls, value: str) -> str:
        cleaned = value.strip()
        parsed = urlparse(cleaned)
        if parsed.scheme not in {"http", "https"} or not parsed.hostname:
            raise ValueError("feed_url must be an absolute HTTP or HTTPS URL")
        if parsed.username or parsed.password:
            raise ValueError("feed_url must not contain credentials")
        return cleaned


class WebPublicationRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    company_id: int
    source_kind: str
    author: str | None
    summary: str | None
    content: str | None
    categories: list[str]
    topics: list[str]
    published_at: datetime
    date_is_inferred: bool
    first_seen_at: datetime
    last_seen_at: datetime


class WebPublicationDetail(WebPublicationRead):
    title: str
    url: str


class WebFeedCollectResponse(BaseModel):
    collector_run_id: int
    company_id: int
    source_kind: str
    feed_url: str
    platform: str
    site_url: str | None
    feed_format: str
    collected_at: datetime
    truncated: bool
    received: int
    imported: int
    duplicates: int
    events_created: int
    signals_created: int
    hypotheses_created: int
    publications: list[WebPublicationDetail]


class PublicationTopicTrend(BaseModel):
    topic: str
    current_count: int
    previous_count: int
    change_percent: float | None
    publication_ids: list[int]
    source_urls: list[str]

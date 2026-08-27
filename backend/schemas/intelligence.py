from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class EventRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    company_id: int
    document_id: int | None
    event_type: str
    event_date: datetime
    properties: dict[str, Any]
    confidence: float
    extractor_version: str


class SignalRead(BaseModel):
    id: int
    company_id: int
    signal_type: str
    period_start: datetime
    period_end: datetime
    value: float
    baseline_value: float
    change_percent: float | None
    confidence: float
    metadata: dict[str, Any]


class EvidenceRead(BaseModel):
    signal: SignalRead
    weight: float


class HypothesisRead(BaseModel):
    id: int
    company_id: int
    type: str
    title: str
    description: str
    confidence: float
    confidence_level: Literal["low", "medium", "high"]
    period_start: datetime
    period_end: datetime
    model_version: str
    evidence: list[EvidenceRead] = Field(default_factory=list)


class TimelineItem(BaseModel):
    kind: Literal["fact", "signal", "hypothesis"]
    occurred_at: datetime
    title: str
    description: str | None = None
    confidence: float | None = None
    reference_id: int


class HiringPoint(BaseModel):
    period_start: datetime
    vacancy_count: int


class HiringAnalytics(BaseModel):
    company_id: int
    days: int
    current_count: int
    previous_count: int
    change_percent: float | None
    series: list[HiringPoint]


class TechnologyTrend(BaseModel):
    skill: str
    current_count: int
    previous_count: int
    change_percent: float | None

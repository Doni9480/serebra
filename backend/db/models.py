from datetime import datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import (
    JSON,
    BigInteger,
    DateTime,
    ForeignKey,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from backend.db.base import Base, TimestampMixin, utcnow


class Company(TimestampMixin, Base):
    __tablename__ = "companies"

    id: Mapped[int] = mapped_column(primary_key=True)
    name: Mapped[str] = mapped_column(String(200), unique=True, index=True)
    domain: Mapped[str | None] = mapped_column(String(255), unique=True)
    description: Mapped[str | None] = mapped_column(Text)
    industry: Mapped[str | None] = mapped_column(String(120), index=True)
    country: Mapped[str | None] = mapped_column(String(120), index=True)

    sources: Mapped[list["Source"]] = relationship(
        back_populates="company", cascade="all, delete-orphan"
    )
    documents: Mapped[list["Document"]] = relationship(
        back_populates="company", cascade="all, delete-orphan"
    )
    vacancies: Mapped[list["Vacancy"]] = relationship(
        back_populates="company", cascade="all, delete-orphan"
    )
    github_repositories: Mapped[list["GitHubRepository"]] = relationship(
        back_populates="company", cascade="all, delete-orphan"
    )
    web_publications: Mapped[list["WebPublication"]] = relationship(
        back_populates="company", cascade="all, delete-orphan"
    )
    events: Mapped[list["Event"]] = relationship(
        back_populates="company", cascade="all, delete-orphan"
    )
    signals: Mapped[list["Signal"]] = relationship(
        back_populates="company", cascade="all, delete-orphan"
    )
    hypotheses: Mapped[list["Hypothesis"]] = relationship(
        back_populates="company", cascade="all, delete-orphan"
    )
    collector_runs: Mapped[list["CollectorRun"]] = relationship(back_populates="company")
    merge_records: Mapped[list["CompanyMerge"]] = relationship(
        back_populates="canonical_company", cascade="all, delete-orphan"
    )


class CompanyMerge(TimestampMixin, Base):
    __tablename__ = "company_merges"

    id: Mapped[int] = mapped_column(primary_key=True)
    canonical_company_id: Mapped[int] = mapped_column(
        ForeignKey("companies.id", ondelete="CASCADE"), index=True
    )
    merged_company_id: Mapped[int] = mapped_column(unique=True, index=True)
    merged_name: Mapped[str] = mapped_column(String(200))
    merged_domain: Mapped[str | None] = mapped_column(String(255))
    identity_key: Mapped[str] = mapped_column(String(200), index=True)
    summary: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)

    canonical_company: Mapped[Company] = relationship(back_populates="merge_records")


class Source(TimestampMixin, Base):
    __tablename__ = "sources"
    __table_args__ = (UniqueConstraint("company_id", "type", "url"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(
        ForeignKey("companies.id", ondelete="CASCADE"), index=True
    )
    type: Mapped[str] = mapped_column(String(40), index=True)
    platform: Mapped[str] = mapped_column(String(100))
    url: Mapped[str] = mapped_column(String(1000))

    company: Mapped[Company] = relationship(back_populates="sources")
    documents: Mapped[list["Document"]] = relationship(
        back_populates="source", cascade="all, delete-orphan"
    )


class Document(TimestampMixin, Base):
    __tablename__ = "documents"
    __table_args__ = (
        UniqueConstraint("source_id", "external_id"),
        UniqueConstraint("source_id", "content_hash"),
        Index("ix_documents_company_published", "company_id", "published_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(
        ForeignKey("companies.id", ondelete="CASCADE"), index=True
    )
    source_id: Mapped[int] = mapped_column(ForeignKey("sources.id", ondelete="CASCADE"))
    external_id: Mapped[str] = mapped_column(String(255))
    url: Mapped[str] = mapped_column(String(1000))
    title: Mapped[str] = mapped_column(String(500))
    raw_text: Mapped[str] = mapped_column(Text)
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    collected_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    content_hash: Mapped[str] = mapped_column(String(64), index=True)

    company: Mapped[Company] = relationship(back_populates="documents")
    source: Mapped[Source] = relationship(back_populates="documents")
    vacancy: Mapped["Vacancy | None"] = relationship(
        back_populates="document", cascade="all, delete-orphan", uselist=False
    )
    github_repository: Mapped["GitHubRepository | None"] = relationship(
        back_populates="document", cascade="all, delete-orphan", uselist=False
    )
    web_publication: Mapped["WebPublication | None"] = relationship(
        back_populates="document", cascade="all, delete-orphan", uselist=False
    )
    events: Mapped[list["Event"]] = relationship(
        back_populates="document", cascade="all, delete-orphan"
    )


class Vacancy(TimestampMixin, Base):
    __tablename__ = "vacancies"
    __table_args__ = (
        Index("ix_vacancies_company_published", "company_id", "published_at"),
        Index("ix_vacancies_company_status", "company_id", "status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(
        ForeignKey("companies.id", ondelete="CASCADE"), index=True
    )
    document_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), unique=True
    )
    title: Mapped[str] = mapped_column(String(500))
    normalized_title: Mapped[str] = mapped_column(String(200), index=True)
    location: Mapped[str | None] = mapped_column(String(255))
    country: Mapped[str | None] = mapped_column(String(120), index=True)
    salary_from: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    salary_to: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    currency: Mapped[str | None] = mapped_column(String(3))
    skills: Mapped[list[str]] = mapped_column(JSON, default=list)
    seniority: Mapped[str | None] = mapped_column(String(40), index=True)
    experience: Mapped[str | None] = mapped_column(String(120))
    department: Mapped[str | None] = mapped_column(String(100), index=True)
    employment_type: Mapped[str | None] = mapped_column(String(40))
    remote_type: Mapped[str | None] = mapped_column(String(40), index=True)
    source_url: Mapped[str] = mapped_column(String(1000))
    details_url: Mapped[str | None] = mapped_column(String(1000))
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    status: Mapped[str] = mapped_column(String(20), default="active", index=True)
    first_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)

    company: Mapped[Company] = relationship(back_populates="vacancies")
    document: Mapped[Document] = relationship(back_populates="vacancy")


class GitHubRepository(TimestampMixin, Base):
    __tablename__ = "github_repositories"
    __table_args__ = (
        Index("ix_github_repositories_company_created", "company_id", "repository_created_at"),
        Index("ix_github_repositories_company_status", "company_id", "status"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(
        ForeignKey("companies.id", ondelete="CASCADE"), index=True
    )
    document_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), unique=True
    )
    github_id: Mapped[int] = mapped_column(BigInteger, unique=True, index=True)
    organization: Mapped[str] = mapped_column(String(100), index=True)
    name: Mapped[str] = mapped_column(String(200))
    full_name: Mapped[str] = mapped_column(String(300))
    description: Mapped[str | None] = mapped_column(Text)
    html_url: Mapped[str] = mapped_column(String(1000))
    default_branch: Mapped[str | None] = mapped_column(String(200))
    primary_language: Mapped[str | None] = mapped_column(String(100), index=True)
    languages: Mapped[dict[str, int]] = mapped_column(JSON, default=dict)
    topics: Mapped[list[str]] = mapped_column(JSON, default=list)
    stars: Mapped[int] = mapped_column(default=0)
    forks: Mapped[int] = mapped_column(default=0)
    open_issues: Mapped[int] = mapped_column(default=0)
    is_fork: Mapped[bool] = mapped_column(default=False)
    is_archived: Mapped[bool] = mapped_column(default=False)
    license_spdx: Mapped[str | None] = mapped_column(String(80))
    repository_created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    repository_updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    pushed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), index=True)
    first_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    status: Mapped[str] = mapped_column(String(20), default="active", index=True)

    company: Mapped[Company] = relationship(back_populates="github_repositories")
    document: Mapped[Document] = relationship(back_populates="github_repository")


class WebPublication(TimestampMixin, Base):
    __tablename__ = "web_publications"
    __table_args__ = (
        Index("ix_web_publications_company_published", "company_id", "published_at"),
        Index("ix_web_publications_company_kind", "company_id", "source_kind"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(
        ForeignKey("companies.id", ondelete="CASCADE"), index=True
    )
    document_id: Mapped[int] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), unique=True
    )
    source_kind: Mapped[str] = mapped_column(String(40), index=True)
    author: Mapped[str | None] = mapped_column(String(300))
    summary: Mapped[str | None] = mapped_column(Text)
    content: Mapped[str | None] = mapped_column(Text)
    categories: Mapped[list[str]] = mapped_column(JSON, default=list)
    topics: Mapped[list[str]] = mapped_column(JSON, default=list)
    published_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    date_is_inferred: Mapped[bool] = mapped_column(default=False)
    first_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    company: Mapped[Company] = relationship(back_populates="web_publications")
    document: Mapped[Document] = relationship(back_populates="web_publication")

    @property
    def title(self) -> str:
        return self.document.title

    @property
    def url(self) -> str:
        return self.document.url


class CollectorRun(TimestampMixin, Base):
    __tablename__ = "collector_runs"
    __table_args__ = (
        Index("ix_collector_runs_collector_started", "collector", "started_at"),
        Index("ix_collector_runs_status_started", "status", "started_at"),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    collector: Mapped[str] = mapped_column(String(80), index=True)
    source_url: Mapped[str | None] = mapped_column(String(1000))
    company_id: Mapped[int | None] = mapped_column(
        ForeignKey("companies.id", ondelete="SET NULL"), index=True
    )
    status: Mapped[str] = mapped_column(String(20), default="running", index=True)
    triggered_by: Mapped[str] = mapped_column(String(40), default="api")
    started_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    duration_ms: Mapped[int | None]
    parameters: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    metrics: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    error_message: Mapped[str | None] = mapped_column(Text)

    company: Mapped[Company | None] = relationship(back_populates="collector_runs")


class ExchangeRate(TimestampMixin, Base):
    __tablename__ = "exchange_rates"
    __table_args__ = (
        UniqueConstraint("base_currency", "quote_currency", "effective_at", "source"),
        Index(
            "ix_exchange_rates_pair_effective",
            "base_currency",
            "quote_currency",
            "effective_at",
        ),
    )

    id: Mapped[int] = mapped_column(primary_key=True)
    base_currency: Mapped[str] = mapped_column(String(3), index=True)
    quote_currency: Mapped[str] = mapped_column(String(3), index=True)
    rate: Mapped[Decimal] = mapped_column(Numeric(20, 8))
    effective_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    source: Mapped[str] = mapped_column(String(160))
    source_url: Mapped[str | None] = mapped_column(String(1000))


class Event(TimestampMixin, Base):
    __tablename__ = "events"
    __table_args__ = (Index("ix_events_company_date", "company_id", "event_date"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(
        ForeignKey("companies.id", ondelete="CASCADE"), index=True
    )
    document_id: Mapped[int | None] = mapped_column(
        ForeignKey("documents.id", ondelete="CASCADE"), index=True
    )
    event_type: Mapped[str] = mapped_column(String(80), index=True)
    event_date: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    properties: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    confidence: Mapped[float] = mapped_column(default=1.0)
    extractor_version: Mapped[str] = mapped_column(String(80), default="rules-v1")

    company: Mapped[Company] = relationship(back_populates="events")
    document: Mapped[Document | None] = relationship(back_populates="events")


class Signal(TimestampMixin, Base):
    __tablename__ = "signals"
    __table_args__ = (Index("ix_signals_company_period", "company_id", "period_end"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(
        ForeignKey("companies.id", ondelete="CASCADE"), index=True
    )
    signal_type: Mapped[str] = mapped_column(String(80), index=True)
    period_start: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    period_end: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    value: Mapped[float] = mapped_column()
    baseline_value: Mapped[float] = mapped_column()
    change_percent: Mapped[float | None] = mapped_column()
    confidence: Mapped[float] = mapped_column()
    metadata_json: Mapped[dict[str, Any]] = mapped_column("metadata", JSON, default=dict)

    company: Mapped[Company] = relationship(back_populates="signals")
    evidence_for: Mapped[list["HypothesisEvidence"]] = relationship(
        back_populates="signal", cascade="all, delete-orphan"
    )


class Hypothesis(TimestampMixin, Base):
    __tablename__ = "hypotheses"
    __table_args__ = (Index("ix_hypotheses_company_period", "company_id", "period_end"),)

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(
        ForeignKey("companies.id", ondelete="CASCADE"), index=True
    )
    type: Mapped[str] = mapped_column(String(80), index=True)
    title: Mapped[str] = mapped_column(String(300))
    description: Mapped[str] = mapped_column(Text)
    confidence: Mapped[float] = mapped_column()
    period_start: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    period_end: Mapped[datetime] = mapped_column(DateTime(timezone=True))
    model_version: Mapped[str] = mapped_column(String(80), default="rules-v1")

    company: Mapped[Company] = relationship(back_populates="hypotheses")
    evidence: Mapped[list["HypothesisEvidence"]] = relationship(
        back_populates="hypothesis", cascade="all, delete-orphan"
    )


class HypothesisEvidence(Base):
    __tablename__ = "hypothesis_evidence"

    hypothesis_id: Mapped[int] = mapped_column(
        ForeignKey("hypotheses.id", ondelete="CASCADE"), primary_key=True
    )
    signal_id: Mapped[int] = mapped_column(
        ForeignKey("signals.id", ondelete="CASCADE"), primary_key=True
    )
    weight: Mapped[float] = mapped_column(default=1.0)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, nullable=False
    )

    hypothesis: Mapped[Hypothesis] = relationship(back_populates="evidence")
    signal: Mapped[Signal] = relationship(back_populates="evidence_for")

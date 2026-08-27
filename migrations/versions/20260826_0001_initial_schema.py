"""Initial evidence-first intelligence schema.

Revision ID: 20260826_0001
Revises:
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "20260826_0001"
down_revision: str | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    ]


def upgrade() -> None:
    op.create_table(
        "companies",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(length=200), nullable=False),
        sa.Column("domain", sa.String(length=255), nullable=True),
        sa.Column("description", sa.Text(), nullable=True),
        sa.Column("industry", sa.String(length=120), nullable=True),
        sa.Column("country", sa.String(length=120), nullable=True),
        *_timestamps(),
        sa.UniqueConstraint("domain"),
    )
    op.create_index("ix_companies_country", "companies", ["country"])
    op.create_index("ix_companies_industry", "companies", ["industry"])
    op.create_index("ix_companies_name", "companies", ["name"], unique=True)

    op.create_table(
        "sources",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "company_id",
            sa.Integer(),
            sa.ForeignKey("companies.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("type", sa.String(length=40), nullable=False),
        sa.Column("platform", sa.String(length=100), nullable=False),
        sa.Column("url", sa.String(length=1000), nullable=False),
        *_timestamps(),
        sa.UniqueConstraint("company_id", "type", "url"),
    )
    op.create_index("ix_sources_company_id", "sources", ["company_id"])
    op.create_index("ix_sources_type", "sources", ["type"])

    op.create_table(
        "documents",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "company_id",
            sa.Integer(),
            sa.ForeignKey("companies.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "source_id",
            sa.Integer(),
            sa.ForeignKey("sources.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("external_id", sa.String(length=255), nullable=False),
        sa.Column("url", sa.String(length=1000), nullable=False),
        sa.Column("title", sa.String(length=500), nullable=False),
        sa.Column("raw_text", sa.Text(), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("collected_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("content_hash", sa.String(length=64), nullable=False),
        *_timestamps(),
        sa.UniqueConstraint("source_id", "content_hash"),
        sa.UniqueConstraint("source_id", "external_id"),
    )
    op.create_index("ix_documents_company_id", "documents", ["company_id"])
    op.create_index("ix_documents_company_published", "documents", ["company_id", "published_at"])
    op.create_index("ix_documents_content_hash", "documents", ["content_hash"])
    op.create_index("ix_documents_published_at", "documents", ["published_at"])

    op.create_table(
        "vacancies",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "company_id",
            sa.Integer(),
            sa.ForeignKey("companies.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "document_id",
            sa.Integer(),
            sa.ForeignKey("documents.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column("title", sa.String(length=500), nullable=False),
        sa.Column("normalized_title", sa.String(length=200), nullable=False),
        sa.Column("location", sa.String(length=255), nullable=True),
        sa.Column("country", sa.String(length=120), nullable=True),
        sa.Column("salary_from", sa.Numeric(14, 2), nullable=True),
        sa.Column("salary_to", sa.Numeric(14, 2), nullable=True),
        sa.Column("currency", sa.String(length=3), nullable=True),
        sa.Column("skills", sa.JSON(), nullable=False),
        sa.Column("seniority", sa.String(length=40), nullable=True),
        sa.Column("experience", sa.String(length=120), nullable=True),
        sa.Column("department", sa.String(length=100), nullable=True),
        sa.Column("employment_type", sa.String(length=40), nullable=True),
        sa.Column("remote_type", sa.String(length=40), nullable=True),
        sa.Column("source_url", sa.String(length=1000), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=True), nullable=False),
        *_timestamps(),
    )
    op.create_index("ix_vacancies_company_id", "vacancies", ["company_id"])
    op.create_index("ix_vacancies_company_published", "vacancies", ["company_id", "published_at"])
    op.create_index("ix_vacancies_country", "vacancies", ["country"])
    op.create_index("ix_vacancies_department", "vacancies", ["department"])
    op.create_index("ix_vacancies_normalized_title", "vacancies", ["normalized_title"])
    op.create_index("ix_vacancies_published_at", "vacancies", ["published_at"])
    op.create_index("ix_vacancies_remote_type", "vacancies", ["remote_type"])
    op.create_index("ix_vacancies_seniority", "vacancies", ["seniority"])

    op.create_table(
        "events",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "company_id",
            sa.Integer(),
            sa.ForeignKey("companies.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "document_id",
            sa.Integer(),
            sa.ForeignKey("documents.id", ondelete="CASCADE"),
            nullable=True,
        ),
        sa.Column("event_type", sa.String(length=80), nullable=False),
        sa.Column("event_date", sa.DateTime(timezone=True), nullable=False),
        sa.Column("properties", sa.JSON(), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("extractor_version", sa.String(length=80), nullable=False),
        *_timestamps(),
    )
    op.create_index("ix_events_company_date", "events", ["company_id", "event_date"])
    op.create_index("ix_events_company_id", "events", ["company_id"])
    op.create_index("ix_events_document_id", "events", ["document_id"])
    op.create_index("ix_events_event_date", "events", ["event_date"])
    op.create_index("ix_events_event_type", "events", ["event_type"])

    op.create_table(
        "signals",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "company_id",
            sa.Integer(),
            sa.ForeignKey("companies.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("signal_type", sa.String(length=80), nullable=False),
        sa.Column("period_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("period_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("value", sa.Float(), nullable=False),
        sa.Column("baseline_value", sa.Float(), nullable=False),
        sa.Column("change_percent", sa.Float(), nullable=True),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("metadata", sa.JSON(), nullable=False),
        *_timestamps(),
    )
    op.create_index("ix_signals_company_id", "signals", ["company_id"])
    op.create_index("ix_signals_company_period", "signals", ["company_id", "period_end"])
    op.create_index("ix_signals_signal_type", "signals", ["signal_type"])

    op.create_table(
        "hypotheses",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column(
            "company_id",
            sa.Integer(),
            sa.ForeignKey("companies.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("type", sa.String(length=80), nullable=False),
        sa.Column("title", sa.String(length=300), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False),
        sa.Column("period_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("period_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("model_version", sa.String(length=80), nullable=False),
        *_timestamps(),
    )
    op.create_index("ix_hypotheses_company_id", "hypotheses", ["company_id"])
    op.create_index("ix_hypotheses_company_period", "hypotheses", ["company_id", "period_end"])
    op.create_index("ix_hypotheses_type", "hypotheses", ["type"])

    op.create_table(
        "hypothesis_evidence",
        sa.Column(
            "hypothesis_id",
            sa.Integer(),
            sa.ForeignKey("hypotheses.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column(
            "signal_id",
            sa.Integer(),
            sa.ForeignKey("signals.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("weight", sa.Float(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )


def downgrade() -> None:
    op.drop_table("hypothesis_evidence")
    op.drop_index("ix_hypotheses_type", table_name="hypotheses")
    op.drop_index("ix_hypotheses_company_period", table_name="hypotheses")
    op.drop_index("ix_hypotheses_company_id", table_name="hypotheses")
    op.drop_table("hypotheses")
    op.drop_index("ix_signals_signal_type", table_name="signals")
    op.drop_index("ix_signals_company_period", table_name="signals")
    op.drop_index("ix_signals_company_id", table_name="signals")
    op.drop_table("signals")
    op.drop_index("ix_events_event_type", table_name="events")
    op.drop_index("ix_events_event_date", table_name="events")
    op.drop_index("ix_events_document_id", table_name="events")
    op.drop_index("ix_events_company_id", table_name="events")
    op.drop_index("ix_events_company_date", table_name="events")
    op.drop_table("events")
    op.drop_index("ix_vacancies_seniority", table_name="vacancies")
    op.drop_index("ix_vacancies_remote_type", table_name="vacancies")
    op.drop_index("ix_vacancies_published_at", table_name="vacancies")
    op.drop_index("ix_vacancies_normalized_title", table_name="vacancies")
    op.drop_index("ix_vacancies_department", table_name="vacancies")
    op.drop_index("ix_vacancies_country", table_name="vacancies")
    op.drop_index("ix_vacancies_company_published", table_name="vacancies")
    op.drop_index("ix_vacancies_company_id", table_name="vacancies")
    op.drop_table("vacancies")
    op.drop_index("ix_documents_published_at", table_name="documents")
    op.drop_index("ix_documents_content_hash", table_name="documents")
    op.drop_index("ix_documents_company_published", table_name="documents")
    op.drop_index("ix_documents_company_id", table_name="documents")
    op.drop_table("documents")
    op.drop_index("ix_sources_type", table_name="sources")
    op.drop_index("ix_sources_company_id", table_name="sources")
    op.drop_table("sources")
    op.drop_index("ix_companies_name", table_name="companies")
    op.drop_index("ix_companies_industry", table_name="companies")
    op.drop_index("ix_companies_country", table_name="companies")
    op.drop_table("companies")

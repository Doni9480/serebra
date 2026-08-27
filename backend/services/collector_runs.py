from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import Session

from backend.db.base import utcnow
from backend.db.models import CollectorRun


def _aware(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def start_collector_run(
    session: Session,
    *,
    collector: str,
    source_url: str | None,
    company_id: int | None = None,
    triggered_by: str,
    parameters: dict[str, Any] | None = None,
) -> CollectorRun:
    run = CollectorRun(
        collector=collector,
        source_url=source_url,
        company_id=company_id,
        status="running",
        triggered_by=triggered_by,
        parameters=parameters or {},
        metrics={},
    )
    session.add(run)
    session.flush()
    return run


def finish_collector_run(
    run: CollectorRun,
    *,
    status: str,
    metrics: dict[str, Any] | None = None,
    error_message: str | None = None,
    finished_at: datetime | None = None,
) -> CollectorRun:
    if status not in {"succeeded", "failed"}:
        raise ValueError("collector run status must be succeeded or failed")
    finished = _aware(finished_at or utcnow())
    started = _aware(run.started_at)
    run.status = status
    run.finished_at = finished
    run.duration_ms = max(0, round((finished - started).total_seconds() * 1000))
    run.metrics = metrics or {}
    run.error_message = error_message
    return run

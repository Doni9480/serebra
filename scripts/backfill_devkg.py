"""Backfill older DevKG Telegram vacancies in resumable batches."""

import argparse
import asyncio
import json
from typing import Any

from backend.collectors.devkg import DEVKG_PREVIEW_URL, collect_devkg
from backend.core.config import get_settings
from backend.db.base import Base, SessionLocal, engine
from backend.db.models import CollectorRun
from backend.services.collector_runs import finish_collector_run, start_collector_run
from backend.services.market_ingestion import import_devkg_market_snapshot


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start-before-message-id", type=int)
    parser.add_argument("--batch-pages", type=int, default=10)
    parser.add_argument("--batch-limit", type=int, default=1000)
    parser.add_argument("--max-batches", type=int, default=20)
    parser.add_argument("--days", type=int, default=90, help="Analytics comparison period")
    parser.add_argument(
        "--without-details",
        action="store_true",
        help="Skip requests to full DevKG vacancy cards",
    )
    return parser.parse_args()


def _validate(args: argparse.Namespace) -> None:
    if args.start_before_message_id is not None and args.start_before_message_id < 1:
        raise SystemExit("--start-before-message-id must be positive")
    if not 1 <= args.batch_pages <= 20:
        raise SystemExit("--batch-pages must be between 1 and 20")
    if not 1 <= args.batch_limit <= 1000:
        raise SystemExit("--batch-limit must be between 1 and 1000")
    if not 1 <= args.max_batches <= 1000:
        raise SystemExit("--max-batches must be between 1 and 1000")
    if not 7 <= args.days <= 365:
        raise SystemExit("--days must be between 7 and 365")


def _progress(
    *,
    batches: int,
    messages_scanned: int,
    vacancies_found: int,
    imported: int,
    duplicates: int,
    events_created: int,
    details_loaded: int,
    details_failed: int,
    next_before_message_id: int | None,
    reached_history_end: bool,
) -> dict[str, Any]:
    return {
        "batches": batches,
        "messages_scanned": messages_scanned,
        "vacancies_found": vacancies_found,
        "imported": imported,
        "duplicates": duplicates,
        "events_created": events_created,
        "details_loaded": details_loaded,
        "details_failed": details_failed,
        "next_before_message_id": next_before_message_id,
        "reached_history_end": reached_history_end,
    }


async def run(args: argparse.Namespace) -> dict[str, Any]:
    settings = get_settings()
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as session:
        run_record = start_collector_run(
            session,
            collector="devkg_backfill",
            source_url=DEVKG_PREVIEW_URL,
            triggered_by="cli",
            parameters={
                "start_before_message_id": args.start_before_message_id,
                "batch_pages": args.batch_pages,
                "batch_limit": args.batch_limit,
                "max_batches": args.max_batches,
                "recalculate_days": args.days,
                "include_details": not args.without_details,
            },
        )
        session.commit()
        run_id = run_record.id

    cursor = args.start_before_message_id
    totals = {
        "batches": 0,
        "messages_scanned": 0,
        "vacancies_found": 0,
        "imported": 0,
        "duplicates": 0,
        "events_created": 0,
        "details_loaded": 0,
        "details_failed": 0,
    }
    reached_history_end = False
    try:
        for _ in range(args.max_batches):
            snapshot = await collect_devkg(
                pages=args.batch_pages,
                limit=args.batch_limit,
                timeout_seconds=settings.collector_timeout_seconds,
                include_details=not args.without_details,
                detail_concurrency=settings.devkg_detail_concurrency,
                before_message_id=cursor,
            )
            with SessionLocal() as session:
                result = import_devkg_market_snapshot(
                    session,
                    snapshot,
                    recalculate_days=args.days,
                )
                totals["batches"] += 1
                totals["messages_scanned"] += snapshot.messages_scanned
                totals["vacancies_found"] += len(snapshot.vacancies)
                totals["imported"] += result.imported
                totals["duplicates"] += result.duplicates
                totals["events_created"] += result.events_created
                totals["details_loaded"] += snapshot.details_loaded
                totals["details_failed"] += snapshot.details_failed
                reached_history_end = snapshot.reached_history_end
                next_cursor = snapshot.next_before_message_id
                run_record = session.get(CollectorRun, run_id)
                if run_record is not None:
                    run_record.metrics = _progress(
                        **totals,
                        next_before_message_id=next_cursor,
                        reached_history_end=reached_history_end,
                    )
                session.commit()
            if reached_history_end or next_cursor is None or next_cursor == cursor:
                cursor = next_cursor
                break
            cursor = next_cursor
    except Exception as exc:
        with SessionLocal() as session:
            run_record = session.get(CollectorRun, run_id)
            if run_record is not None:
                finish_collector_run(
                    run_record,
                    status="failed",
                    metrics=_progress(
                        **totals,
                        next_before_message_id=cursor,
                        reached_history_end=reached_history_end,
                    ),
                    error_message=str(exc),
                )
                session.commit()
        raise

    metrics = _progress(
        **totals,
        next_before_message_id=cursor,
        reached_history_end=reached_history_end,
    )
    with SessionLocal() as session:
        run_record = session.get(CollectorRun, run_id)
        if run_record is not None:
            finish_collector_run(run_record, status="succeeded", metrics=metrics)
            session.commit()
    return {"collector_run_id": run_id, "status": "succeeded", **metrics}


def main() -> None:
    args = parse_args()
    _validate(args)
    result = asyncio.run(run(args))
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()

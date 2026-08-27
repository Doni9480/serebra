"""Continuously poll the public DevKG vacancy feed and persist each cycle."""

import argparse
import asyncio
import json
from datetime import UTC, datetime
from typing import Any

from backend.collectors.devkg import DEVKG_PREVIEW_URL, collect_devkg
from backend.core.config import get_settings
from backend.db.base import Base, SessionLocal, engine
from backend.db.models import CollectorRun
from backend.services.collector_runs import finish_collector_run, start_collector_run
from backend.services.market_ingestion import import_devkg_market_snapshot


def parse_args() -> argparse.Namespace:
    settings = get_settings()
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pages", type=int, default=settings.devkg_poll_pages)
    parser.add_argument("--limit", type=int, default=settings.devkg_poll_limit)
    parser.add_argument("--days", type=int, default=30, help="Analytics comparison period")
    parser.add_argument(
        "--interval-seconds",
        type=int,
        default=settings.devkg_poll_interval_seconds,
    )
    parser.add_argument("--once", action="store_true", help="Run one cycle and exit")
    parser.add_argument(
        "--without-details",
        action="store_true",
        help="Skip requests to full DevKG vacancy cards",
    )
    return parser.parse_args()


def _validate(args: argparse.Namespace) -> None:
    if not 1 <= args.pages <= 20:
        raise SystemExit("--pages must be between 1 and 20")
    if not 1 <= args.limit <= 1000:
        raise SystemExit("--limit must be between 1 and 1000")
    if not 7 <= args.days <= 365:
        raise SystemExit("--days must be between 7 and 365")
    if not args.once and args.interval_seconds < 60:
        raise SystemExit("--interval-seconds must be at least 60")


async def poll_once(args: argparse.Namespace) -> dict[str, Any]:
    settings = get_settings()
    with SessionLocal() as session:
        run = start_collector_run(
            session,
            collector="devkg",
            source_url=DEVKG_PREVIEW_URL,
            triggered_by="poller",
            parameters={
                "pages": args.pages,
                "limit": args.limit,
                "recalculate_days": args.days,
                "include_details": not args.without_details,
            },
        )
        session.commit()
        run_id = run.id
    try:
        snapshot = await collect_devkg(
            pages=args.pages,
            limit=args.limit,
            timeout_seconds=settings.collector_timeout_seconds,
            include_details=not args.without_details,
            detail_concurrency=settings.devkg_detail_concurrency,
        )
        with SessionLocal() as session:
            result = import_devkg_market_snapshot(
                session,
                snapshot,
                recalculate_days=args.days,
            )
            run = session.get(CollectorRun, run_id)
            if run is not None:
                finish_collector_run(
                    run,
                    status="succeeded",
                    metrics={
                        "messages_scanned": snapshot.messages_scanned,
                        "vacancies_found": len(snapshot.vacancies),
                        "details_loaded": snapshot.details_loaded,
                        "details_failed": snapshot.details_failed,
                        "next_before_message_id": snapshot.next_before_message_id,
                        **result.__dict__,
                    },
                )
            session.commit()
    except Exception as exc:
        with SessionLocal() as session:
            run = session.get(CollectorRun, run_id)
            if run is not None:
                finish_collector_run(run, status="failed", error_message=str(exc))
                session.commit()
        raise
    return {
        "status": "ok",
        "collector_run_id": run_id,
        "collected_at": snapshot.collected_at.isoformat(),
        "messages_scanned": snapshot.messages_scanned,
        "vacancies_found": len(snapshot.vacancies),
        "details_loaded": snapshot.details_loaded,
        "details_failed": snapshot.details_failed,
        "next_before_message_id": snapshot.next_before_message_id,
        **result.__dict__,
    }


async def run(args: argparse.Namespace) -> int:
    Base.metadata.create_all(bind=engine)
    while True:
        try:
            payload = await poll_once(args)
        except Exception as exc:  # the daemon must report and retry the next bounded cycle
            payload = {
                "status": "error",
                "failed_at": datetime.now(UTC).isoformat(),
                "error": str(exc),
            }
            print(json.dumps(payload, ensure_ascii=False), flush=True)
            if args.once:
                return 1
        else:
            print(json.dumps(payload, ensure_ascii=False), flush=True)
            if args.once:
                return 0
        await asyncio.sleep(args.interval_seconds)


def main() -> None:
    args = parse_args()
    _validate(args)
    try:
        exit_code = asyncio.run(run(args))
    except KeyboardInterrupt:
        exit_code = 130
    raise SystemExit(exit_code)


if __name__ == "__main__":
    main()

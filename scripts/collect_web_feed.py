"""Collect an RSS/Atom feed from a company site or engineering blog."""

import argparse
import asyncio
import json

from backend.collectors.web_feed import ALLOWED_SOURCE_KINDS, collect_web_feed
from backend.core.config import get_settings
from backend.db.base import Base, SessionLocal, engine
from backend.db.models import CollectorRun, Company
from backend.services.collector_runs import finish_collector_run, start_collector_run
from backend.services.web_ingestion import import_web_feed


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("company_id", type=int)
    parser.add_argument("source_kind", choices=sorted(ALLOWED_SOURCE_KINDS))
    parser.add_argument("feed_url", help="Public RSS or Atom feed URL")
    parser.add_argument("--max-entries", type=int, default=200)
    parser.add_argument("--days", type=int, default=90, help="Analytics comparison period")
    return parser.parse_args()


def _validate(args: argparse.Namespace) -> None:
    if args.company_id < 1:
        raise SystemExit("company_id must be positive")
    if not 1 <= args.max_entries <= 1000:
        raise SystemExit("--max-entries must be between 1 and 1000")
    if not 7 <= args.days <= 365:
        raise SystemExit("--days must be between 7 and 365")


def main() -> None:
    args = parse_args()
    _validate(args)
    settings = get_settings()
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as session:
        company = session.get(Company, args.company_id)
        if company is None:
            raise SystemExit(f"Company {args.company_id} not found")
        run = start_collector_run(
            session,
            collector="web_feed",
            source_url=args.feed_url,
            company_id=company.id,
            triggered_by="cli",
            parameters={
                "feed_url": args.feed_url,
                "source_kind": args.source_kind,
                "max_entries": args.max_entries,
                "recalculate_days": args.days,
            },
        )
        session.commit()
        run_id = run.id

    try:
        snapshot = asyncio.run(
            collect_web_feed(
                args.feed_url,
                source_kind=args.source_kind,
                max_entries=args.max_entries,
                timeout_seconds=settings.collector_timeout_seconds,
                max_response_bytes=settings.web_feed_max_response_bytes,
            )
        )
        with SessionLocal() as session:
            company = session.get(Company, args.company_id)
            if company is None:
                raise RuntimeError(f"Company {args.company_id} no longer exists")
            result = import_web_feed(
                session,
                company,
                snapshot,
                recalculate_days=args.days,
            )
            metrics = {
                "feed_format": snapshot.feed_format,
                "truncated": snapshot.truncated,
                "received": result.received,
                "imported": result.imported,
                "duplicates": result.duplicates,
                "events_created": result.events_created,
                "signals_created": result.signals_created,
                "hypotheses_created": result.hypotheses_created,
            }
            run = session.get(CollectorRun, run_id)
            if run is not None:
                finish_collector_run(run, status="succeeded", metrics=metrics)
            session.commit()
    except Exception as exc:
        with SessionLocal() as session:
            run = session.get(CollectorRun, run_id)
            if run is not None:
                finish_collector_run(run, status="failed", error_message=str(exc))
                session.commit()
        raise

    print(
        json.dumps(
            {
                "collector_run_id": run_id,
                "company_id": args.company_id,
                "source_kind": snapshot.source_kind,
                "feed_url": snapshot.feed_url,
                "platform": snapshot.platform,
                "site_url": snapshot.site_url,
                "feed_format": snapshot.feed_format,
                "collected_at": snapshot.collected_at.isoformat(),
                **metrics,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()

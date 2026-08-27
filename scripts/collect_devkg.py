"""Collect vacancy posts from the public DevKG Telegram channel."""

import argparse
import asyncio
import json

from backend.collectors.devkg import DEVKG_PREVIEW_URL, collect_devkg
from backend.core.config import get_settings
from backend.db.base import Base, SessionLocal, engine
from backend.db.models import CollectorRun
from backend.services.collector_runs import finish_collector_run, start_collector_run
from backend.services.market_ingestion import import_devkg_market_snapshot


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pages", type=int, default=1, choices=range(1, 21))
    parser.add_argument("--limit", type=int, default=100)
    parser.add_argument(
        "--before-message-id",
        type=int,
        help="Continue collecting messages older than this Telegram message ID",
    )
    parser.add_argument("--days", type=int, default=30, help="Analytics comparison period")
    parser.add_argument(
        "--preview",
        action="store_true",
        help="Print parsed vacancies without writing to the database",
    )
    parser.add_argument(
        "--without-details",
        action="store_true",
        help="Skip requests to full DevKG vacancy cards",
    )
    return parser.parse_args()


def _vacancy_json(item) -> dict:
    vacancy = item.vacancy
    return {
        "external_id": vacancy.external_id,
        "company": item.company_name,
        "title": vacancy.title,
        "location": vacancy.location,
        "country": vacancy.country,
        "salary_from": str(vacancy.salary_from) if vacancy.salary_from is not None else None,
        "salary_to": str(vacancy.salary_to) if vacancy.salary_to is not None else None,
        "currency": vacancy.currency,
        "remote_type": vacancy.remote_type,
        "published_at": vacancy.published_at.isoformat(),
        "telegram_url": vacancy.url,
        "details_url": f"https://devkg.com/tg/{vacancy.external_id}",
    }


def main() -> None:
    args = parse_args()
    if not 1 <= args.limit <= 1000:
        raise SystemExit("--limit must be between 1 and 1000")
    if not 7 <= args.days <= 365:
        raise SystemExit("--days must be between 7 and 365")

    settings = get_settings()
    run_id = None
    if not args.preview:
        Base.metadata.create_all(bind=engine)
        with SessionLocal() as session:
            run = start_collector_run(
                session,
                collector="devkg",
                source_url=DEVKG_PREVIEW_URL,
                triggered_by="cli",
                parameters={
                    "pages": args.pages,
                    "limit": args.limit,
                    "recalculate_days": args.days,
                    "include_details": not args.without_details,
                    "before_message_id": args.before_message_id,
                },
            )
            session.commit()
            run_id = run.id
    try:
        snapshot = asyncio.run(
            collect_devkg(
                pages=args.pages,
                limit=args.limit,
                timeout_seconds=settings.collector_timeout_seconds,
                include_details=not args.without_details,
                detail_concurrency=settings.devkg_detail_concurrency,
                before_message_id=args.before_message_id,
            )
        )
    except Exception as exc:
        if run_id is not None:
            with SessionLocal() as session:
                run = session.get(CollectorRun, run_id)
                if run is not None:
                    finish_collector_run(run, status="failed", error_message=str(exc))
                    session.commit()
        raise

    result = None
    if not args.preview:
        with SessionLocal() as session:
            try:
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
                            "reached_history_end": snapshot.reached_history_end,
                            **result.__dict__,
                        },
                    )
                session.commit()
            except Exception as exc:
                session.rollback()
                run = session.get(CollectorRun, run_id)
                if run is not None:
                    finish_collector_run(run, status="failed", error_message=str(exc))
                    session.commit()
                raise

    print(
        json.dumps(
            {
                "channel": "@findwork",
                "source_url": snapshot.source.url,
                "collected_at": snapshot.collected_at.isoformat(),
                "messages_scanned": snapshot.messages_scanned,
                "vacancies_found": len(snapshot.vacancies),
                "details_loaded": snapshot.details_loaded,
                "details_failed": snapshot.details_failed,
                "next_before_message_id": snapshot.next_before_message_id,
                "reached_history_end": snapshot.reached_history_end,
                "persisted": not args.preview,
                "collector_run_id": run_id,
                "import_result": result.__dict__ if result else None,
                "vacancies": [_vacancy_json(item) for item in snapshot.vacancies],
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()

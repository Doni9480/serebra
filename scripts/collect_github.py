"""Collect public repositories for a company's GitHub organization."""

import argparse
import asyncio
import json

from backend.collectors.github import GITHUB_API_ROOT, collect_github_repositories
from backend.core.config import get_settings
from backend.db.base import Base, SessionLocal, engine
from backend.db.models import CollectorRun, Company
from backend.services.collector_runs import finish_collector_run, start_collector_run
from backend.services.github_ingestion import import_github_snapshot


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("company_id", type=int)
    parser.add_argument("organization", help="Public GitHub organization login")
    parser.add_argument("--max-repositories", type=int, default=500)
    parser.add_argument("--days", type=int, default=90, help="Analytics comparison period")
    parser.add_argument(
        "--without-languages",
        action="store_true",
        help="Skip per-repository language requests",
    )
    parser.add_argument(
        "--without-releases",
        action="store_true",
        help="Skip per-repository release requests",
    )
    parser.add_argument(
        "--without-events",
        action="store_true",
        help="Skip the public organization events request",
    )
    parser.add_argument("--max-releases-per-repository", type=int, default=20)
    parser.add_argument("--max-events", type=int, default=100)
    return parser.parse_args()


def _validate(args: argparse.Namespace) -> None:
    if args.company_id < 1:
        raise SystemExit("company_id must be positive")
    if not 1 <= args.max_repositories <= 5000:
        raise SystemExit("--max-repositories must be between 1 and 5000")
    if not 1 <= args.max_releases_per_repository <= 100:
        raise SystemExit("--max-releases-per-repository must be between 1 and 100")
    if not 1 <= args.max_events <= 100:
        raise SystemExit("--max-events must be between 1 and 100")
    if not 7 <= args.days <= 365:
        raise SystemExit("--days must be between 7 and 365")


def main() -> None:
    args = parse_args()
    _validate(args)
    settings = get_settings()
    organization = args.organization.strip().lower()
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as session:
        company = session.get(Company, args.company_id)
        if company is None:
            raise SystemExit(f"Company {args.company_id} not found")
        run = start_collector_run(
            session,
            collector="github",
            source_url=f"{GITHUB_API_ROOT}/orgs/{organization}/repos",
            company_id=company.id,
            triggered_by="cli",
            parameters={
                "organization": organization,
                "max_repositories": args.max_repositories,
                "recalculate_days": args.days,
                "include_languages": not args.without_languages,
                "include_releases": not args.without_releases,
                "include_events": not args.without_events,
                "max_releases_per_repository": args.max_releases_per_repository,
                "max_events": args.max_events,
                "token_configured": bool(settings.github_token),
            },
        )
        session.commit()
        run_id = run.id

    try:
        snapshot = asyncio.run(
            collect_github_repositories(
                organization,
                max_repositories=args.max_repositories,
                include_languages=not args.without_languages,
                include_releases=not args.without_releases,
                include_events=not args.without_events,
                max_releases_per_repository=args.max_releases_per_repository,
                max_events=args.max_events,
                language_concurrency=settings.github_language_concurrency,
                timeout_seconds=settings.collector_timeout_seconds,
                api_version=settings.github_api_version,
                token=settings.github_token,
            )
        )
        with SessionLocal() as session:
            company = session.get(Company, args.company_id)
            result = import_github_snapshot(
                session,
                company,
                snapshot,
                recalculate_days=args.days,
            )
            metrics = {
                "complete_snapshot": snapshot.complete_snapshot,
                "pages_loaded": snapshot.pages_loaded,
                "languages_loaded": snapshot.languages_loaded,
                "languages_failed": snapshot.languages_failed,
                "releases_loaded": snapshot.releases_loaded,
                "release_requests_failed": snapshot.release_requests_failed,
                "activities_loaded": snapshot.activities_loaded,
                "activity_requests_failed": snapshot.activity_requests_failed,
                "received": result.received,
                "imported": result.imported,
                "duplicates": result.duplicates,
                "releases_imported": result.releases_imported,
                "release_duplicates": result.release_duplicates,
                "activities_imported": result.activities_imported,
                "activity_duplicates": result.activity_duplicates,
                "unavailable": result.unavailable,
                "reappeared": result.reappeared,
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
                "organization": organization,
                "source_url": snapshot.source.url,
                "collected_at": snapshot.collected_at.isoformat(),
                **metrics,
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()

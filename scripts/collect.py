"""Collect a complete public Greenhouse vacancy snapshot."""

import argparse
import asyncio
import json

from backend.collectors.greenhouse import GREENHOUSE_API_ROOT, collect_greenhouse
from backend.core.config import get_settings
from backend.db.base import Base, SessionLocal, engine
from backend.db.models import CollectorRun, Company
from backend.services.collector_runs import finish_collector_run, start_collector_run
from backend.services.company_consolidation import find_company_by_identity
from backend.services.company_normalization import normalize_company_name
from backend.services.ingestion import import_vacancies


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("company", help="Company name")
    parser.add_argument("board_token", help="Token from the Greenhouse job board URL")
    parser.add_argument("--domain", help="Company domain when creating a new company")
    parser.add_argument("--days", type=int, default=30, help="Analytics comparison period")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    settings = get_settings()
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as session:
        normalized_name = normalize_company_name(args.company)
        company = find_company_by_identity(session, normalized_name)
        if company is None:
            company = Company(name=normalized_name, domain=args.domain)
            session.add(company)
            session.flush()
        elif company.domain is None and args.domain:
            company.domain = args.domain
        run = start_collector_run(
            session,
            collector="greenhouse",
            source_url=f"{GREENHOUSE_API_ROOT}/{args.board_token}/jobs",
            company_id=company.id,
            triggered_by="cli",
            parameters={"board_token": args.board_token, "recalculate_days": args.days},
        )
        session.commit()
        company_id = company.id
        run_id = run.id
    try:
        snapshot = asyncio.run(
            collect_greenhouse(
                args.board_token,
                timeout_seconds=settings.collector_timeout_seconds,
                max_jobs=settings.collector_max_jobs,
            )
        )
    except Exception as exc:
        with SessionLocal() as session:
            run = session.get(CollectorRun, run_id)
            if run is not None:
                finish_collector_run(run, status="failed", error_message=str(exc))
                session.commit()
        raise

    with SessionLocal() as session:
        company = session.get(Company, company_id)
        try:
            result = import_vacancies(
                session,
                company,
                snapshot.source,
                snapshot.vacancies,
                recalculate_days=args.days,
                complete_snapshot=True,
                observed_at=snapshot.collected_at,
            )
            run = session.get(CollectorRun, run_id)
            if run is not None:
                finish_collector_run(run, status="succeeded", metrics=result.__dict__)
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
                    "company_id": company_id,
                    "collector_run_id": run_id,
                    "platform": snapshot.source.platform,
                    "source_url": snapshot.source.url,
                    "collected_at": snapshot.collected_at.isoformat(),
                    **result.__dict__,
                },
                ensure_ascii=False,
                indent=2,
            )
        )


if __name__ == "__main__":
    main()

"""Import a JSON vacancy batch and recalculate company intelligence."""

import argparse
import json
from pathlib import Path

from backend.db.base import Base, SessionLocal, engine
from backend.db.models import Company
from backend.schemas.vacancy import VacancyImportRequest
from backend.services.company_consolidation import find_company_by_identity
from backend.services.company_normalization import normalize_company_name
from backend.services.ingestion import import_vacancies


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("company", help="Company name")
    parser.add_argument("file", type=Path, help="JSON file with source and vacancies")
    parser.add_argument("--domain", help="Company domain when creating a new company")
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    payload = VacancyImportRequest.model_validate_json(args.file.read_text(encoding="utf-8"))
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
        result = import_vacancies(
            session,
            company,
            payload.source,
            payload.vacancies,
            recalculate_days=payload.recalculate_days,
        )
        session.commit()
        print(
            json.dumps(
                {"company_id": company.id, **result.__dict__},
                ensure_ascii=False,
                indent=2,
            )
        )


if __name__ == "__main__":
    main()

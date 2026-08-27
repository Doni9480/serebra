from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.db.base import get_session
from backend.db.models import Company, CompanyMerge
from backend.schemas.comparison import CompanyComparisonRead
from backend.services.company_comparison import compare_companies

router = APIRouter(prefix="/compare", tags=["comparison"])


def _resolve_company(session: Session, company_id: int) -> Company | None:
    company = session.get(Company, company_id)
    if company is not None:
        return company
    merge = session.scalar(select(CompanyMerge).where(CompanyMerge.merged_company_id == company_id))
    return session.get(Company, merge.canonical_company_id) if merge is not None else None


@router.get("/companies", response_model=CompanyComparisonRead)
async def get_company_comparison(
    company_ids: list[int] = Query(min_length=2, max_length=10),
    days: int = Query(default=30, ge=7, le=365),
    technology_limit: int = Query(default=8, ge=1, le=30),
    session: Session = Depends(get_session),
):
    companies: list[Company] = []
    seen: set[int] = set()
    for company_id in company_ids:
        company = _resolve_company(session, company_id)
        if company is None:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Company {company_id} not found",
            )
        if company.id not in seen:
            companies.append(company)
            seen.add(company.id)
    if len(companies) < 2:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="At least two distinct companies are required",
        )
    return compare_companies(
        session,
        companies,
        days=days,
        technology_limit=technology_limit,
    )

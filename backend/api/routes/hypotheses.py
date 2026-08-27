from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from backend.api.serializers import hypothesis_read
from backend.db.base import get_session
from backend.db.models import Hypothesis, HypothesisEvidence
from backend.schemas.intelligence import EvidenceRead

router = APIRouter(prefix="/hypotheses", tags=["hypotheses"])


@router.get("/{hypothesis_id}/evidence", response_model=list[EvidenceRead])
async def get_hypothesis_evidence(hypothesis_id: int, session: Session = Depends(get_session)):
    hypothesis = session.scalar(
        select(Hypothesis)
        .where(Hypothesis.id == hypothesis_id)
        .options(selectinload(Hypothesis.evidence).selectinload(HypothesisEvidence.signal))
    )
    if hypothesis is None:
        raise HTTPException(status_code=404, detail="Hypothesis not found")
    return hypothesis_read(hypothesis).evidence

from backend.db.models import Hypothesis, Signal
from backend.schemas.intelligence import EvidenceRead, HypothesisRead, SignalRead


def signal_read(signal: Signal) -> SignalRead:
    return SignalRead(
        id=signal.id,
        company_id=signal.company_id,
        signal_type=signal.signal_type,
        period_start=signal.period_start,
        period_end=signal.period_end,
        value=signal.value,
        baseline_value=signal.baseline_value,
        change_percent=signal.change_percent,
        confidence=signal.confidence,
        metadata=signal.metadata_json,
    )


def confidence_level(value: float) -> str:
    if value >= 0.8:
        return "high"
    if value >= 0.6:
        return "medium"
    return "low"


def hypothesis_read(hypothesis: Hypothesis, *, include_evidence: bool = True) -> HypothesisRead:
    evidence = []
    if include_evidence:
        evidence = [
            EvidenceRead(signal=signal_read(item.signal), weight=item.weight)
            for item in sorted(hypothesis.evidence, key=lambda item: item.weight, reverse=True)
        ]
    return HypothesisRead(
        id=hypothesis.id,
        company_id=hypothesis.company_id,
        type=hypothesis.type,
        title=hypothesis.title,
        description=hypothesis.description,
        confidence=hypothesis.confidence,
        confidence_level=confidence_level(hypothesis.confidence),
        period_start=hypothesis.period_start,
        period_end=hypothesis.period_end,
        model_version=hypothesis.model_version,
        evidence=evidence,
    )

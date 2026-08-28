from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.db.models import Hypothesis, HypothesisEvidence, Signal, Vacancy
from backend.services.normalization import is_ai_vacancy

VACANCY_SIGNAL_TYPES = {
    "AI_HIRING_GROWTH",
    "DEPARTMENT_GROWTH",
    "GEOGRAPHIC_GROWTH",
    "HIRING_ACCELERATION",
    "HIRING_SLOWDOWN",
    "TECHNOLOGY_GROWTH",
}


@dataclass(frozen=True)
class IntelligenceResult:
    signals_created: int
    hypotheses_created: int


def _source_urls(vacancies: list[Vacancy]) -> list[str]:
    return [item.details_url or item.source_url for item in vacancies]


def _aware(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def percentage_change(current: int | float, previous: int | float) -> float | None:
    if previous == 0:
        return None
    return round(((current - previous) / previous) * 100, 2)


def _signal_confidence(current: int, previous: int, change: float | None) -> float:
    volume = min((current + previous) / 20, 1.0)
    magnitude = 1.0 if change is None else min(abs(change) / 100, 1.0)
    # Official vacancy feeds are high quality, but the MVP has only one source type.
    return round(min(0.9, 0.48 + 0.22 * volume + 0.2 * magnitude), 2)


def _split_periods(
    vacancies: list[Vacancy], days: int
) -> tuple[list[Vacancy], list[Vacancy], datetime, datetime, datetime]:
    if not vacancies:
        now = datetime.now(UTC)
        return [], [], now - timedelta(days=days), now, now - timedelta(days=days * 2)
    period_end = max(_aware(item.published_at) for item in vacancies)
    current_start = period_end - timedelta(days=days)
    previous_start = current_start - timedelta(days=days)
    current = [
        item for item in vacancies if current_start < _aware(item.published_at) <= period_end
    ]
    previous = [
        item for item in vacancies if previous_start < _aware(item.published_at) <= current_start
    ]
    return current, previous, current_start, period_end, previous_start


def _dimension_counter(
    vacancies: list[Vacancy], getter: Callable[[Vacancy], list[str]]
) -> Counter[str]:
    counts: Counter[str] = Counter()
    for vacancy in vacancies:
        counts.update(set(filter(None, getter(vacancy))))
    return counts


def _add_signal(
    session: Session,
    *,
    company_id: int,
    signal_type: str,
    current: int,
    previous: int,
    period_start: datetime,
    period_end: datetime,
    metadata: dict[str, Any],
) -> Signal:
    change = percentage_change(current, previous)
    signal = Signal(
        company_id=company_id,
        signal_type=signal_type,
        period_start=period_start,
        period_end=period_end,
        value=current,
        baseline_value=previous,
        change_percent=change,
        confidence=_signal_confidence(current, previous, change),
        metadata_json=metadata,
    )
    session.add(signal)
    return signal


def _is_material_growth(current: int, previous: int, *, minimum: int = 2) -> bool:
    change = percentage_change(current, previous)
    return current >= minimum and (previous == 0 or (change is not None and change >= 25))


def _build_signals(
    session: Session,
    company_id: int,
    current: list[Vacancy],
    previous: list[Vacancy],
    period_start: datetime,
    period_end: datetime,
) -> list[Signal]:
    signals: list[Signal] = []
    total_change = percentage_change(len(current), len(previous))
    if _is_material_growth(len(current), len(previous), minimum=3):
        signals.append(
            _add_signal(
                session,
                company_id=company_id,
                signal_type="HIRING_ACCELERATION",
                current=len(current),
                previous=len(previous),
                period_start=period_start,
                period_end=period_end,
                metadata={
                    "fact": f"Vacancies changed from {len(previous)} to {len(current)}",
                    "source_type": "vacancy",
                    "dimension": "all",
                    "vacancy_ids": [item.id for item in current],
                    "source_urls": _source_urls(current),
                },
            )
        )
    elif total_change is not None and total_change <= -25 and len(previous) >= 3:
        signals.append(
            _add_signal(
                session,
                company_id=company_id,
                signal_type="HIRING_SLOWDOWN",
                current=len(current),
                previous=len(previous),
                period_start=period_start,
                period_end=period_end,
                metadata={
                    "fact": f"Vacancies changed from {len(previous)} to {len(current)}",
                    "source_type": "vacancy",
                    "dimension": "all",
                    "vacancy_ids": [item.id for item in current],
                    "source_urls": _source_urls(current),
                },
            )
        )

    current_ai = [
        vacancy
        for vacancy in current
        if is_ai_vacancy(vacancy.title, vacancy.normalized_title, vacancy.skills)
    ]
    previous_ai = [
        vacancy
        for vacancy in previous
        if is_ai_vacancy(vacancy.title, vacancy.normalized_title, vacancy.skills)
    ]
    if _is_material_growth(len(current_ai), len(previous_ai)):
        signals.append(
            _add_signal(
                session,
                company_id=company_id,
                signal_type="AI_HIRING_GROWTH",
                current=len(current_ai),
                previous=len(previous_ai),
                period_start=period_start,
                period_end=period_end,
                metadata={
                    "fact": (
                        f"AI-related vacancies changed from {len(previous_ai)} to {len(current_ai)}"
                    ),
                    "dimension": "ai_hiring",
                    "source_type": "vacancy",
                    "vacancy_ids": [item.id for item in current_ai],
                    "source_urls": _source_urls(current_ai),
                },
            )
        )

    dimensions: tuple[tuple[str, str, Callable[[Vacancy], list[str]]], ...] = (
        ("TECHNOLOGY_GROWTH", "skill", lambda item: item.skills),
        ("DEPARTMENT_GROWTH", "department", lambda item: [item.department or ""]),
        ("GEOGRAPHIC_GROWTH", "country", lambda item: [item.country or ""]),
    )
    for signal_type, dimension, getter in dimensions:
        current_counts = _dimension_counter(current, getter)
        previous_counts = _dimension_counter(previous, getter)
        for value, count in current_counts.most_common():
            baseline = previous_counts[value]
            if not _is_material_growth(count, baseline):
                continue
            matching = [item for item in current if value in getter(item)]
            signals.append(
                _add_signal(
                    session,
                    company_id=company_id,
                    signal_type=signal_type,
                    current=count,
                    previous=baseline,
                    period_start=period_start,
                    period_end=period_end,
                    metadata={
                        "fact": f"{value}: {baseline} → {count} vacancies",
                        "dimension": dimension,
                        "source_type": "vacancy",
                        "value": value,
                        "vacancy_ids": [item.id for item in matching],
                        "source_urls": _source_urls(matching),
                    },
                )
            )
    session.flush()
    return signals


def _hypothesis_confidence(signals: list[Signal]) -> float:
    weighted = sum(signal.confidence for signal in signals) / len(signals)
    evidence_bonus = min((len(signals) - 1) * 0.04, 0.08)
    source_types = {str(signal.metadata_json.get("source_type", "vacancy")) for signal in signals}
    diversity_bonus = min((len(source_types) - 1) * 0.05, 0.1)
    return round(min(0.93, weighted + evidence_bonus + diversity_bonus), 2)


def _create_hypothesis(
    session: Session,
    *,
    company_id: int,
    hypothesis_type: str,
    title: str,
    description: str,
    signals: list[Signal],
) -> Hypothesis:
    hypothesis = Hypothesis(
        company_id=company_id,
        type=hypothesis_type,
        title=title,
        description=description,
        confidence=_hypothesis_confidence(signals),
        period_start=min(_aware(signal.period_start) for signal in signals),
        period_end=max(_aware(signal.period_end) for signal in signals),
        model_version="rules-v1",
    )
    session.add(hypothesis)
    session.flush()
    for position, signal in enumerate(signals):
        session.add(
            HypothesisEvidence(
                hypothesis_id=hypothesis.id,
                signal_id=signal.id,
                weight=round(1 / (position + 1), 2),
            )
        )
    return hypothesis


def _build_hypotheses(session: Session, company_id: int, signals: list[Signal]) -> list[Hypothesis]:
    hypotheses: list[Hypothesis] = []
    by_type: dict[str, list[Signal]] = {}
    for signal in signals:
        by_type.setdefault(signal.signal_type, []).append(signal)

    vacancy_ai_signals = by_type.get("AI_HIRING_GROWTH", [])
    github_ai_signals = by_type.get("GITHUB_AI_ACTIVITY", [])
    publication_ai_signals = by_type.get("PUBLICATION_AI_ACTIVITY", [])
    ai_signals = vacancy_ai_signals + github_ai_signals + publication_ai_signals
    if ai_signals:
        supporting_tech = [
            signal
            for signal in (
                by_type.get("TECHNOLOGY_GROWTH", [])
                + by_type.get("GITHUB_LANGUAGE_GROWTH", [])
                + by_type.get("PUBLICATION_TECHNOLOGY_GROWTH", [])
            )
            if signal.metadata_json.get("value")
            in {"CUDA", "LangChain", "LLM", "PyTorch", "RAG", "TensorFlow", "vLLM"}
        ][:3]
        evidence = ai_signals + supporting_tech
        source_types = {
            str(signal.metadata_json.get("source_type", "unknown")) for signal in ai_signals
        }
        independent_sources = len(source_types) > 1
        hypotheses.append(
            _create_hypothesis(
                session,
                company_id=company_id,
                hypothesis_type="strategic_hiring_focus",
                title=(
                    "AI / ML activity across independent public sources"
                    if independent_sources
                    else "AI / ML activity increasing"
                ),
                description=(
                    "The observed public activity suggests increased strategic attention to "
                    "AI/ML. This is a hypothesis, not a confirmed company initiative."
                ),
                signals=evidence,
            )
        )

    technology_signals = by_type.get("TECHNOLOGY_GROWTH", [])[:3]
    github_language_signals = by_type.get("GITHUB_LANGUAGE_GROWTH", [])[:3]
    publication_technology_signals = by_type.get("PUBLICATION_TECHNOLOGY_GROWTH", [])[:6]
    technology_by_value: dict[str, list[Signal]] = {}
    for signal in technology_signals + github_language_signals + publication_technology_signals:
        value = signal.metadata_json.get("value")
        if value:
            technology_by_value.setdefault(str(value), []).append(signal)
    cross_source_technology = [
        (value, matching)
        for value, matching in technology_by_value.items()
        if len({str(signal.metadata_json.get("source_type", "unknown")) for signal in matching}) > 1
    ][:3]
    if cross_source_technology:
        technologies = ", ".join(value for value, _ in cross_source_technology)
        evidence = [signal for _, matching in cross_source_technology for signal in matching]
        hypotheses.append(
            _create_hypothesis(
                session,
                company_id=company_id,
                hypothesis_type="technology_shift",
                title=f"Public activity growing for {technologies} across sources",
                description=(
                    "The same technologies are increasingly visible in multiple public source "
                    "types. This independent evidence strengthens, but does not prove, a "
                    "company-wide technology shift."
                ),
                signals=evidence,
            )
        )
    elif technology_signals:
        technologies = ", ".join(
            str(signal.metadata_json.get("value")) for signal in technology_signals
        )
        hypotheses.append(
            _create_hypothesis(
                session,
                company_id=company_id,
                hypothesis_type="technology_shift",
                title=f"Growing demand for {technologies}",
                description=(
                    "The technology mix in published vacancies is changing. Hiring demand alone "
                    "does not prove that a migration has occurred."
                ),
                signals=technology_signals,
            )
        )
    elif github_language_signals:
        technologies = ", ".join(
            str(signal.metadata_json.get("value")) for signal in github_language_signals
        )
        hypotheses.append(
            _create_hypothesis(
                session,
                company_id=company_id,
                hypothesis_type="technology_shift",
                title=f"Growing GitHub activity in {technologies}",
                description=(
                    "New public repositories show increasing activity in these languages. This "
                    "is a repository-level signal, not proof of a company-wide migration."
                ),
                signals=github_language_signals,
            )
        )
    elif publication_technology_signals:
        technologies = ", ".join(
            str(signal.metadata_json.get("value")) for signal in publication_technology_signals[:3]
        )
        hypotheses.append(
            _create_hypothesis(
                session,
                company_id=company_id,
                hypothesis_type="technology_shift",
                title=f"Growing publication focus on {technologies}",
                description=(
                    "These technologies are appearing more often in first-party public "
                    "communications. Publication focus alone does not prove adoption or migration."
                ),
                signals=publication_technology_signals[:3],
            )
        )

    release_signals = by_type.get("GITHUB_RELEASE_GROWTH", [])
    push_signals = by_type.get("GITHUB_PUSH_ACTIVITY_GROWTH", [])
    github_delivery_signals = release_signals + push_signals
    if github_delivery_signals:
        hypotheses.append(
            _create_hypothesis(
                session,
                company_id=company_id,
                hypothesis_type="product_delivery_activity",
                title="Public GitHub delivery activity increasing",
                description=(
                    "The observed public release or push cadence may indicate increased delivery "
                    "activity. Public GitHub events are partial evidence and do not prove a "
                    "company-wide product acceleration."
                ),
                signals=github_delivery_signals,
            )
        )

    publication_activity_signals = by_type.get("PUBLICATION_ACTIVITY_GROWTH", [])
    if publication_activity_signals:
        hypotheses.append(
            _create_hypothesis(
                session,
                company_id=company_id,
                hypothesis_type="public_communication_activity",
                title="First-party public communication activity increasing",
                description=(
                    "The company is publishing more frequently on its official site or engineering "
                    "blog. This is an observed communication shift, not proof of a business change."
                ),
                signals=publication_activity_signals,
            )
        )

    geographic_signals = by_type.get("GEOGRAPHIC_GROWTH", [])[:3]
    if geographic_signals:
        locations = ", ".join(
            str(signal.metadata_json.get("value")) for signal in geographic_signals
        )
        hypotheses.append(
            _create_hypothesis(
                session,
                company_id=company_id,
                hypothesis_type="expansion",
                title=f"Possible geographic expansion in {locations}",
                description=(
                    "Vacancy growth in these locations may indicate expansion. Confirmation from "
                    "an independent source is still required."
                ),
                signals=geographic_signals,
            )
        )

    department_signals = by_type.get("DEPARTMENT_GROWTH", [])[:3]
    if department_signals and not ai_signals:
        departments = ", ".join(
            str(signal.metadata_json.get("value")) for signal in department_signals
        )
        hypotheses.append(
            _create_hypothesis(
                session,
                company_id=company_id,
                hypothesis_type="strategic_hiring_focus",
                title=f"Hiring focus increasing in {departments}",
                description=(
                    "Department-level vacancy growth suggests a hiring priority, but does not by "
                    "itself confirm a broader business strategy."
                ),
                signals=department_signals,
            )
        )
    session.flush()
    return hypotheses


def recalculate_intelligence(
    session: Session, company_id: int, *, days: int = 30
) -> IntelligenceResult:
    old_signals = session.scalars(
        select(Signal).where(
            Signal.company_id == company_id,
            Signal.signal_type.in_(VACANCY_SIGNAL_TYPES),
        )
    ).all()
    for signal in old_signals:
        session.delete(signal)
    session.flush()

    vacancies = list(
        session.scalars(
            select(Vacancy).where(Vacancy.company_id == company_id).order_by(Vacancy.published_at)
        )
    )
    current, previous, current_start, period_end, _ = _split_periods(vacancies, days)
    signals = _build_signals(session, company_id, current, previous, current_start, period_end)
    hypotheses = recalculate_hypotheses(session, company_id)
    return IntelligenceResult(len(signals), len(hypotheses))


def recalculate_hypotheses(session: Session, company_id: int) -> list[Hypothesis]:
    old_hypotheses = session.scalars(
        select(Hypothesis).where(Hypothesis.company_id == company_id)
    ).all()
    for hypothesis in old_hypotheses:
        session.delete(hypothesis)
    session.flush()
    signals = list(
        session.scalars(
            select(Signal)
            .where(Signal.company_id == company_id)
            .order_by(Signal.confidence.desc(), Signal.id)
        )
    )
    return _build_hypotheses(session, company_id, signals)


def period_vacancies(
    session: Session, company_id: int, days: int
) -> tuple[list[Vacancy], list[Vacancy], datetime, datetime]:
    vacancies = list(session.scalars(select(Vacancy).where(Vacancy.company_id == company_id)))
    current, previous, current_start, period_end, _ = _split_periods(vacancies, days)
    return current, previous, current_start, period_end

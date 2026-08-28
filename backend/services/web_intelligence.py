from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.db.models import Signal, WebPublication
from backend.services.intelligence import (
    IntelligenceResult,
    percentage_change,
    recalculate_hypotheses,
)
from backend.services.normalization import AI_SKILLS

PUBLICATION_SIGNAL_TYPES = {
    "PUBLICATION_ACTIVITY_GROWTH",
    "PUBLICATION_AI_ACTIVITY",
    "PUBLICATION_TECHNOLOGY_GROWTH",
}


@dataclass(frozen=True)
class PublicationTopicTrendValue:
    topic: str
    current_count: int
    previous_count: int
    change_percent: float | None
    publication_ids: list[int]
    source_urls: list[str]


def _aware(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def _split_periods(
    publications: list[WebPublication], days: int
) -> tuple[list[WebPublication], list[WebPublication], datetime, datetime]:
    end = (
        max(_aware(item.published_at) for item in publications)
        if publications
        else datetime.now(UTC)
    )
    current_start = end - timedelta(days=days)
    previous_start = current_start - timedelta(days=days)
    current = [item for item in publications if current_start < _aware(item.published_at) <= end]
    previous = [
        item for item in publications if previous_start < _aware(item.published_at) <= current_start
    ]
    return current, previous, current_start, end


def _material_growth(current: int, previous: int, *, minimum: int = 2) -> bool:
    change = percentage_change(current, previous)
    return current >= minimum and (previous == 0 or (change is not None and change >= 25))


def _confidence(current: int, previous: int, change: float | None) -> float:
    volume = min((current + previous) / 12, 1.0)
    magnitude = 1.0 if change is None else min(abs(change) / 100, 1.0)
    # Publisher-controlled content is valuable corroboration, but not independent reporting.
    return round(min(0.82, 0.46 + 0.18 * volume + 0.18 * magnitude), 2)


def _source_urls(publications: list[WebPublication]) -> list[str]:
    return list(dict.fromkeys(item.document.url for item in publications))


def _signal(
    session: Session,
    *,
    company_id: int,
    source_kind: str,
    signal_type: str,
    current: list[WebPublication],
    previous: list[WebPublication],
    period_start: datetime,
    period_end: datetime,
    dimension: str,
    value: str | None = None,
) -> Signal:
    current_count = len(current)
    previous_count = len(previous)
    change = percentage_change(current_count, previous_count)
    label = value or source_kind.replace("_", " ")
    signal = Signal(
        company_id=company_id,
        signal_type=signal_type,
        period_start=period_start,
        period_end=period_end,
        value=current_count,
        baseline_value=previous_count,
        change_percent=change,
        confidence=_confidence(current_count, previous_count, change),
        metadata_json={
            "fact": f"{label}: {previous_count} → {current_count} public publications",
            "source_type": source_kind,
            "dimension": dimension,
            "value": value,
            "publication_ids": [item.id for item in current],
            "source_urls": _source_urls(current),
        },
    )
    session.add(signal)
    return signal


def _has_ai_topic(publication: WebPublication) -> bool:
    return "AI / ML" in publication.topics or bool(AI_SKILLS.intersection(publication.topics))


def recalculate_publication_intelligence(
    session: Session,
    company_id: int,
    *,
    days: int = 90,
) -> IntelligenceResult:
    for signal in session.scalars(
        select(Signal).where(
            Signal.company_id == company_id,
            Signal.signal_type.in_(PUBLICATION_SIGNAL_TYPES),
        )
    ):
        session.delete(signal)
    session.flush()

    publications = list(
        session.scalars(select(WebPublication).where(WebPublication.company_id == company_id))
    )
    signals: list[Signal] = []
    for source_kind in sorted({item.source_kind for item in publications}):
        matching = [item for item in publications if item.source_kind == source_kind]
        current, previous, period_start, period_end = _split_periods(matching, days)
        if _material_growth(len(current), len(previous)):
            signals.append(
                _signal(
                    session,
                    company_id=company_id,
                    source_kind=source_kind,
                    signal_type="PUBLICATION_ACTIVITY_GROWTH",
                    current=current,
                    previous=previous,
                    period_start=period_start,
                    period_end=period_end,
                    dimension="publication_activity",
                )
            )

        current_ai = [item for item in current if _has_ai_topic(item)]
        previous_ai = [item for item in previous if _has_ai_topic(item)]
        if _material_growth(len(current_ai), len(previous_ai)):
            signals.append(
                _signal(
                    session,
                    company_id=company_id,
                    source_kind=source_kind,
                    signal_type="PUBLICATION_AI_ACTIVITY",
                    current=current_ai,
                    previous=previous_ai,
                    period_start=period_start,
                    period_end=period_end,
                    dimension="ai_publications",
                    value="AI / ML",
                )
            )

        current_topics = Counter(
            topic for item in current for topic in set(item.topics) if topic != "AI / ML"
        )
        previous_topics = Counter(
            topic for item in previous for topic in set(item.topics) if topic != "AI / ML"
        )
        for topic, count in current_topics.most_common():
            baseline = previous_topics[topic]
            if not _material_growth(count, baseline):
                continue
            current_topic = [item for item in current if topic in item.topics]
            previous_topic = [item for item in previous if topic in item.topics]
            signals.append(
                _signal(
                    session,
                    company_id=company_id,
                    source_kind=source_kind,
                    signal_type="PUBLICATION_TECHNOLOGY_GROWTH",
                    current=current_topic,
                    previous=previous_topic,
                    period_start=period_start,
                    period_end=period_end,
                    dimension="technology",
                    value=topic,
                )
            )
    session.flush()
    hypotheses = recalculate_hypotheses(session, company_id)
    return IntelligenceResult(signals_created=len(signals), hypotheses_created=len(hypotheses))


def publication_topic_trends(
    session: Session,
    company_id: int,
    *,
    days: int,
    limit: int,
    source_kind: str | None = None,
) -> list[PublicationTopicTrendValue]:
    statement = select(WebPublication).where(WebPublication.company_id == company_id)
    if source_kind:
        statement = statement.where(WebPublication.source_kind == source_kind)
    publications = list(session.scalars(statement))
    current, previous, _, _ = _split_periods(publications, days)
    current_counts = Counter(topic for item in current for topic in set(item.topics))
    previous_counts = Counter(topic for item in previous for topic in set(item.topics))
    values = []
    for topic in current_counts.keys() | previous_counts.keys():
        matching = [item for item in current if topic in item.topics]
        values.append(
            PublicationTopicTrendValue(
                topic=topic,
                current_count=current_counts[topic],
                previous_count=previous_counts[topic],
                change_percent=percentage_change(current_counts[topic], previous_counts[topic]),
                publication_ids=[item.id for item in matching],
                source_urls=_source_urls(matching),
            )
        )
    return sorted(
        values,
        key=lambda item: (item.current_count, item.change_percent or 0, item.topic),
        reverse=True,
    )[:limit]

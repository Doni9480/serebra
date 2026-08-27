from collections import Counter
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.db.models import Event, GitHubRepository, Signal
from backend.services.intelligence import (
    IntelligenceResult,
    percentage_change,
    recalculate_hypotheses,
)

GITHUB_SIGNAL_TYPES = {
    "GITHUB_AI_ACTIVITY",
    "GITHUB_LANGUAGE_GROWTH",
    "GITHUB_PUSH_ACTIVITY_GROWTH",
    "GITHUB_RELEASE_GROWTH",
    "GITHUB_REPOSITORY_GROWTH",
}
AI_MARKERS = {
    "ai",
    "artificial-intelligence",
    "inference",
    "langchain",
    "llm",
    "machine-learning",
    "ml",
    "pytorch",
    "rag",
    "tensorflow",
    "vllm",
}


@dataclass(frozen=True)
class GitHubTechnologyTrendValue:
    language: str
    current_count: int
    previous_count: int
    change_percent: float | None
    repository_ids: list[int]
    source_urls: list[str]


def _aware(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def _split_periods(
    repositories: list[GitHubRepository], days: int
) -> tuple[list[GitHubRepository], list[GitHubRepository], datetime, datetime]:
    if not repositories:
        end = datetime.now(UTC)
    else:
        end = max(_aware(item.repository_created_at) for item in repositories)
    current_start = end - timedelta(days=days)
    previous_start = current_start - timedelta(days=days)
    current = [
        item for item in repositories if current_start < _aware(item.repository_created_at) <= end
    ]
    previous = [
        item
        for item in repositories
        if previous_start < _aware(item.repository_created_at) <= current_start
    ]
    return current, previous, current_start, end


def _split_events(
    events: list[Event], days: int
) -> tuple[list[Event], list[Event], datetime, datetime]:
    if not events:
        end = datetime.now(UTC)
    else:
        end = max(_aware(item.event_date) for item in events)
    current_start = end - timedelta(days=days)
    previous_start = current_start - timedelta(days=days)
    current = [item for item in events if current_start < _aware(item.event_date) <= end]
    previous = [
        item for item in events if previous_start < _aware(item.event_date) <= current_start
    ]
    return current, previous, current_start, end


def _languages(repository: GitHubRepository) -> set[str]:
    values = set(repository.languages)
    if repository.primary_language:
        values.add(repository.primary_language)
    return values


def _is_ai_repository(repository: GitHubRepository) -> bool:
    text_values = {
        repository.name.casefold(),
        *(topic.casefold() for topic in repository.topics),
    }
    if repository.description:
        text_values.update(repository.description.casefold().replace("_", "-").split())
    return any(marker in text_values for marker in AI_MARKERS)


def _confidence(current: int, previous: int, change: float | None) -> float:
    volume = min((current + previous) / 12, 1.0)
    magnitude = 1.0 if change is None else min(abs(change) / 100, 1.0)
    return round(min(0.86, 0.5 + 0.18 * volume + 0.18 * magnitude), 2)


def _material_growth(current: int, previous: int, *, minimum: int = 2) -> bool:
    change = percentage_change(current, previous)
    return current >= minimum and (previous == 0 or (change is not None and change >= 25))


def _signal(
    session: Session,
    *,
    company_id: int,
    signal_type: str,
    current: int,
    previous: int,
    period_start: datetime,
    period_end: datetime,
    repositories: list[GitHubRepository],
    dimension: str,
    value: str | None = None,
) -> Signal:
    change = percentage_change(current, previous)
    fact = f"{previous} → {current} new public repositories"
    if value:
        fact = f"{value}: {previous} → {current} new public repositories"
    signal = Signal(
        company_id=company_id,
        signal_type=signal_type,
        period_start=period_start,
        period_end=period_end,
        value=current,
        baseline_value=previous,
        change_percent=change,
        confidence=_confidence(current, previous, change),
        metadata_json={
            "fact": fact,
            "source_type": "github",
            "dimension": dimension,
            "value": value,
            "repository_ids": [item.id for item in repositories],
            "source_urls": [item.html_url for item in repositories],
        },
    )
    session.add(signal)
    return signal


def _event_signal(
    session: Session,
    *,
    company_id: int,
    signal_type: str,
    current: list[Event],
    previous: list[Event],
    period_start: datetime,
    period_end: datetime,
    dimension: str,
    label: str,
) -> Signal:
    current_count = len(current)
    previous_count = len(previous)
    change = percentage_change(current_count, previous_count)
    source_urls = list(
        dict.fromkeys(
            str(item.properties["source_url"])
            for item in current
            if item.properties.get("source_url")
        )
    )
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
            "fact": f"{label}: {previous_count} → {current_count} public GitHub events",
            "source_type": "github",
            "dimension": dimension,
            "event_ids": [item.id for item in current],
            "source_urls": source_urls,
        },
    )
    session.add(signal)
    return signal


def recalculate_github_intelligence(
    session: Session,
    company_id: int,
    *,
    days: int = 90,
) -> IntelligenceResult:
    for signal in session.scalars(
        select(Signal).where(
            Signal.company_id == company_id,
            Signal.signal_type.in_(GITHUB_SIGNAL_TYPES),
        )
    ):
        session.delete(signal)
    session.flush()

    repositories = list(
        session.scalars(
            select(GitHubRepository).where(
                GitHubRepository.company_id == company_id,
                GitHubRepository.is_fork.is_(False),
                GitHubRepository.status != "unavailable",
            )
        )
    )
    current, previous, period_start, period_end = _split_periods(repositories, days)
    signals: list[Signal] = []
    if _material_growth(len(current), len(previous)):
        signals.append(
            _signal(
                session,
                company_id=company_id,
                signal_type="GITHUB_REPOSITORY_GROWTH",
                current=len(current),
                previous=len(previous),
                period_start=period_start,
                period_end=period_end,
                repositories=current,
                dimension="repositories",
            )
        )

    current_languages = Counter(language for item in current for language in _languages(item))
    previous_languages = Counter(language for item in previous for language in _languages(item))
    for language, count in current_languages.most_common():
        baseline = previous_languages[language]
        if not _material_growth(count, baseline):
            continue
        matching = [item for item in current if language in _languages(item)]
        signals.append(
            _signal(
                session,
                company_id=company_id,
                signal_type="GITHUB_LANGUAGE_GROWTH",
                current=count,
                previous=baseline,
                period_start=period_start,
                period_end=period_end,
                repositories=matching,
                dimension="language",
                value=language,
            )
        )

    current_ai = [item for item in current if _is_ai_repository(item)]
    previous_ai = [item for item in previous if _is_ai_repository(item)]
    if _material_growth(len(current_ai), len(previous_ai)):
        signals.append(
            _signal(
                session,
                company_id=company_id,
                signal_type="GITHUB_AI_ACTIVITY",
                current=len(current_ai),
                previous=len(previous_ai),
                period_start=period_start,
                period_end=period_end,
                repositories=current_ai,
                dimension="ai_repositories",
                value="AI / ML",
            )
        )

    activity_events = list(
        session.scalars(
            select(Event).where(
                Event.company_id == company_id,
                Event.event_type.in_(("github_release", "github_push")),
            )
        )
    )
    for event_type, signal_type, dimension, label in (
        (
            "github_release",
            "GITHUB_RELEASE_GROWTH",
            "release_activity",
            "Public releases",
        ),
        (
            "github_push",
            "GITHUB_PUSH_ACTIVITY_GROWTH",
            "push_activity",
            "Public push activity",
        ),
    ):
        matching_events = [item for item in activity_events if item.event_type == event_type]
        current_matching, previous_matching, event_period_start, event_period_end = _split_events(
            matching_events, days
        )
        if not _material_growth(len(current_matching), len(previous_matching)):
            continue
        signals.append(
            _event_signal(
                session,
                company_id=company_id,
                signal_type=signal_type,
                current=current_matching,
                previous=previous_matching,
                period_start=event_period_start,
                period_end=event_period_end,
                dimension=dimension,
                label=label,
            )
        )
    session.flush()
    hypotheses = recalculate_hypotheses(session, company_id)
    return IntelligenceResult(signals_created=len(signals), hypotheses_created=len(hypotheses))


def github_technology_trends(
    session: Session,
    company_id: int,
    *,
    days: int,
    limit: int,
) -> list[GitHubTechnologyTrendValue]:
    repositories = list(
        session.scalars(
            select(GitHubRepository).where(
                GitHubRepository.company_id == company_id,
                GitHubRepository.is_fork.is_(False),
                GitHubRepository.status != "unavailable",
            )
        )
    )
    current, previous, _, _ = _split_periods(repositories, days)
    current_counts = Counter(language for item in current for language in _languages(item))
    previous_counts = Counter(language for item in previous for language in _languages(item))
    values = []
    for language in current_counts.keys() | previous_counts.keys():
        matching = [item for item in current if language in _languages(item)]
        values.append(
            GitHubTechnologyTrendValue(
                language=language,
                current_count=current_counts[language],
                previous_count=previous_counts[language],
                change_percent=percentage_change(
                    current_counts[language], previous_counts[language]
                ),
                repository_ids=[item.id for item in matching],
                source_urls=[item.html_url for item in matching],
            )
        )
    return sorted(
        values,
        key=lambda item: (item.current_count, item.change_percent or 0, item.language),
        reverse=True,
    )[:limit]

from collections import Counter
from datetime import UTC, datetime, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.db.models import Company, Event, GitHubRepository, Hypothesis, Signal, Vacancy
from backend.schemas.comparison import (
    CompanyComparisonItemRead,
    CompanyComparisonRead,
    ComparisonInsightRead,
    ComparisonMetricRead,
    ComparisonTechnologyRead,
)
from backend.services.intelligence import percentage_change
from backend.services.normalization import is_ai_vacancy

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


def _aware(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def _in_period(value: datetime, start: datetime, end: datetime) -> bool:
    observed = _aware(value)
    return start < observed <= end


def _metric(current: int, previous: int) -> ComparisonMetricRead:
    return ComparisonMetricRead(
        current_count=current,
        previous_count=previous,
        change_percent=percentage_change(current, previous),
    )


def _is_ai_repository(repository: GitHubRepository) -> bool:
    values = {
        repository.name.casefold(),
        *(topic.casefold() for topic in repository.topics),
    }
    if repository.description:
        values.update(repository.description.casefold().replace("_", "-").split())
    return any(marker in values for marker in AI_MARKERS)


def _technologies(
    current_vacancies: list[Vacancy],
    previous_vacancies: list[Vacancy],
    current_repositories: list[GitHubRepository],
    previous_repositories: list[GitHubRepository],
    *,
    limit: int,
) -> list[ComparisonTechnologyRead]:
    current_skills = Counter(skill for item in current_vacancies for skill in set(item.skills))
    previous_skills = Counter(skill for item in previous_vacancies for skill in set(item.skills))
    current_languages = Counter(
        language
        for item in current_repositories
        for language in set(item.languages)
        | ({item.primary_language} if item.primary_language else set())
    )
    previous_languages = Counter(
        language
        for item in previous_repositories
        for language in set(item.languages)
        | ({item.primary_language} if item.primary_language else set())
    )
    names = (
        current_skills.keys()
        | previous_skills.keys()
        | current_languages.keys()
        | previous_languages.keys()
    )
    values = []
    for name in names:
        current = current_skills[name] + current_languages[name]
        previous = previous_skills[name] + previous_languages[name]
        values.append(
            ComparisonTechnologyRead(
                name=name,
                current_vacancies=current_skills[name],
                previous_vacancies=previous_skills[name],
                current_repositories=current_languages[name],
                previous_repositories=previous_languages[name],
                current_count=current,
                previous_count=previous,
                change_percent=percentage_change(current, previous),
            )
        )
    return sorted(
        values,
        key=lambda item: (item.current_count, item.change_percent or 0, item.name),
        reverse=True,
    )[:limit]


def compare_companies(
    session: Session,
    companies: list[Company],
    *,
    days: int,
    technology_limit: int,
) -> CompanyComparisonRead:
    company_ids = [item.id for item in companies]
    vacancies = list(session.scalars(select(Vacancy).where(Vacancy.company_id.in_(company_ids))))
    repositories = list(
        session.scalars(
            select(GitHubRepository).where(
                GitHubRepository.company_id.in_(company_ids),
                GitHubRepository.is_fork.is_(False),
                GitHubRepository.status != "unavailable",
            )
        )
    )
    events = list(
        session.scalars(
            select(Event).where(
                Event.company_id.in_(company_ids),
                Event.event_type.in_(("github_release", "github_push")),
            )
        )
    )
    observed_dates = [item.published_at for item in vacancies]
    observed_dates.extend(item.repository_created_at for item in repositories)
    observed_dates.extend(item.event_date for item in events)
    period_end = max((_aware(item) for item in observed_dates), default=datetime.now(UTC))
    period_start = period_end - timedelta(days=days)
    previous_period_start = period_start - timedelta(days=days)

    signals = [
        item
        for item in session.scalars(select(Signal).where(Signal.company_id.in_(company_ids)))
        if previous_period_start <= _aware(item.period_end) <= period_end
    ]
    hypotheses = list(
        item
        for item in session.scalars(
            select(Hypothesis).where(Hypothesis.company_id.in_(company_ids))
        )
        if previous_period_start <= _aware(item.period_end) <= period_end
    )
    result = []
    for company in companies:
        company_vacancies = [item for item in vacancies if item.company_id == company.id]
        company_repositories = [item for item in repositories if item.company_id == company.id]
        company_events = [item for item in events if item.company_id == company.id]
        current_vacancies = [
            item
            for item in company_vacancies
            if _in_period(item.published_at, period_start, period_end)
        ]
        previous_vacancies = [
            item
            for item in company_vacancies
            if _in_period(item.published_at, previous_period_start, period_start)
        ]
        current_repositories = [
            item
            for item in company_repositories
            if _in_period(item.repository_created_at, period_start, period_end)
        ]
        previous_repositories = [
            item
            for item in company_repositories
            if _in_period(item.repository_created_at, previous_period_start, period_start)
        ]
        current_releases = [
            item
            for item in company_events
            if item.event_type == "github_release"
            and _in_period(item.event_date, period_start, period_end)
        ]
        previous_releases = [
            item
            for item in company_events
            if item.event_type == "github_release"
            and _in_period(item.event_date, previous_period_start, period_start)
        ]
        current_pushes = [
            item
            for item in company_events
            if item.event_type == "github_push"
            and _in_period(item.event_date, period_start, period_end)
        ]
        previous_pushes = [
            item
            for item in company_events
            if item.event_type == "github_push"
            and _in_period(item.event_date, previous_period_start, period_start)
        ]
        current_ai = sum(
            is_ai_vacancy(item.title, item.normalized_title, item.skills)
            for item in current_vacancies
        ) + sum(_is_ai_repository(item) for item in current_repositories)
        previous_ai = sum(
            is_ai_vacancy(item.title, item.normalized_title, item.skills)
            for item in previous_vacancies
        ) + sum(_is_ai_repository(item) for item in previous_repositories)
        company_signals = [item for item in signals if item.company_id == company.id]
        strongest_signal = max(
            company_signals,
            key=lambda item: (item.confidence, abs(item.change_percent or 0)),
            default=None,
        )
        company_hypotheses = [item for item in hypotheses if item.company_id == company.id]
        strongest_hypothesis = max(
            company_hypotheses,
            key=lambda item: item.confidence,
            default=None,
        )
        result.append(
            CompanyComparisonItemRead(
                company_id=company.id,
                name=company.name,
                domain=company.domain,
                industry=company.industry,
                country=company.country,
                hiring=_metric(len(current_vacancies), len(previous_vacancies)),
                github_repositories=_metric(len(current_repositories), len(previous_repositories)),
                github_releases=_metric(len(current_releases), len(previous_releases)),
                github_push_activity=_metric(len(current_pushes), len(previous_pushes)),
                ai_activity=_metric(current_ai, previous_ai),
                technologies=_technologies(
                    current_vacancies,
                    previous_vacancies,
                    current_repositories,
                    previous_repositories,
                    limit=technology_limit,
                ),
                strongest_signal=(
                    ComparisonInsightRead(
                        type=strongest_signal.signal_type,
                        title=str(
                            strongest_signal.metadata_json.get("fact")
                            or strongest_signal.signal_type
                        ),
                        confidence=strongest_signal.confidence,
                        change_percent=strongest_signal.change_percent,
                    )
                    if strongest_signal
                    else None
                ),
                strongest_hypothesis=(
                    ComparisonInsightRead(
                        type=strongest_hypothesis.type,
                        title=strongest_hypothesis.title,
                        confidence=strongest_hypothesis.confidence,
                    )
                    if strongest_hypothesis
                    else None
                ),
            )
        )
    return CompanyComparisonRead(
        days=days,
        previous_period_start=previous_period_start,
        period_start=period_start,
        period_end=period_end,
        companies=result,
    )

import hashlib
import json
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.collectors.github import (
    CollectedGitHubRepositories,
    GitHubActivitySnapshot,
    GitHubReleaseSnapshot,
    GitHubRepositorySnapshot,
)
from backend.db.models import Company, Document, Event, GitHubRepository, Source
from backend.services.github_intelligence import recalculate_github_intelligence


@dataclass(frozen=True)
class GitHubImportResult:
    received: int
    imported: int
    duplicates: int
    releases_imported: int
    release_duplicates: int
    activities_imported: int
    activity_duplicates: int
    unavailable: int
    reappeared: int
    events_created: int
    signals_created: int
    hypotheses_created: int
    repositories: list[GitHubRepository]


def _aware(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def _raw_text(repository: GitHubRepositorySnapshot) -> str:
    return json.dumps(repository.raw, ensure_ascii=False, sort_keys=True, separators=(",", ":"))


def _content_hash(raw_text: str) -> str:
    return hashlib.sha256(raw_text.encode()).hexdigest()


def _source(session: Session, company_id: int, snapshot: CollectedGitHubRepositories) -> Source:
    return _typed_source(
        session,
        company_id=company_id,
        source_type="github",
        platform="GitHub",
        url=snapshot.source.url,
    )


def _typed_source(
    session: Session,
    *,
    company_id: int,
    source_type: str,
    platform: str,
    url: str,
) -> Source:
    source = session.scalar(
        select(Source).where(
            Source.company_id == company_id,
            Source.type == source_type,
            Source.url == url,
        )
    )
    if source is not None:
        return source
    source = Source(
        company_id=company_id,
        type=source_type,
        platform=platform,
        url=url,
    )
    session.add(source)
    session.flush()
    return source


def _event(
    repository: GitHubRepository,
    *,
    event_type: str,
    event_date: datetime,
) -> Event:
    return Event(
        company_id=repository.company_id,
        document_id=repository.document_id,
        event_type=event_type,
        event_date=event_date,
        properties={
            "repository_id": repository.id,
            "github_id": repository.github_id,
            "title": repository.name,
            "full_name": repository.full_name,
            "languages": repository.languages,
            "topics": repository.topics,
            "source_url": repository.html_url,
        },
        confidence=0.9,
        extractor_version="github-rest-v1",
    )


def _update_repository(
    repository: GitHubRepository,
    item: GitHubRepositorySnapshot,
    observed_at: datetime,
) -> None:
    repository.organization = item.organization
    repository.name = item.name
    repository.full_name = item.full_name
    repository.description = item.description
    repository.html_url = item.html_url
    repository.default_branch = item.default_branch
    repository.primary_language = item.primary_language
    repository.languages = item.languages
    repository.topics = item.topics
    repository.stars = item.stars
    repository.forks = item.forks
    repository.open_issues = item.open_issues
    repository.is_fork = item.is_fork
    repository.is_archived = item.is_archived
    repository.license_spdx = item.license_spdx
    repository.repository_created_at = item.repository_created_at
    repository.repository_updated_at = item.repository_updated_at
    repository.pushed_at = item.pushed_at
    repository.last_seen_at = observed_at


def _import_release(
    session: Session,
    company: Company,
    item: GitHubReleaseSnapshot,
    observation_time: datetime,
) -> bool:
    source_url = f"https://api.github.com/repos/{item.repository_full_name}/releases"
    source = _typed_source(
        session,
        company_id=company.id,
        source_type="github_release",
        platform="GitHub Releases",
        url=source_url,
    )
    external_id = str(item.github_id)
    raw_text = json.dumps(item.raw, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    document = session.scalar(
        select(Document).where(
            Document.source_id == source.id,
            Document.external_id == external_id,
        )
    )
    if document is not None:
        document.url = item.html_url
        document.title = item.name or item.tag_name
        document.raw_text = raw_text
        document.published_at = item.published_at
        document.collected_at = observation_time
        document.content_hash = _content_hash(raw_text)
        return False
    document = Document(
        company_id=company.id,
        source_id=source.id,
        external_id=external_id,
        url=item.html_url,
        title=item.name or item.tag_name,
        raw_text=raw_text,
        published_at=item.published_at,
        collected_at=observation_time,
        content_hash=_content_hash(raw_text),
    )
    session.add(document)
    session.flush()
    session.add(
        Event(
            company_id=company.id,
            document_id=document.id,
            event_type="github_release",
            event_date=item.published_at,
            properties={
                "github_release_id": item.github_id,
                "repository_github_id": item.repository_github_id,
                "repository": item.repository_full_name,
                "title": item.name or item.tag_name,
                "tag_name": item.tag_name,
                "author": item.author_login,
                "prerelease": item.is_prerelease,
                "source_url": item.html_url,
            },
            confidence=0.95,
            extractor_version="github-rest-v1",
        )
    )
    return True


def _activity_event_type(event_type: str) -> str:
    names = {
        "CreateEvent": "github_create",
        "ForkEvent": "github_fork",
        "IssuesEvent": "github_issue_activity",
        "PullRequestEvent": "github_pull_request",
        "PushEvent": "github_push",
        "ReleaseEvent": "github_release_activity",
        "WatchEvent": "github_watch",
    }
    return names.get(event_type, "github_activity")


def _import_activity(
    session: Session,
    company: Company,
    organization: str,
    item: GitHubActivitySnapshot,
    observation_time: datetime,
) -> bool:
    source_url = f"https://api.github.com/orgs/{organization}/events"
    source = _typed_source(
        session,
        company_id=company.id,
        source_type="github_activity",
        platform="GitHub Public Events",
        url=source_url,
    )
    raw_text = json.dumps(item.raw, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    document = session.scalar(
        select(Document).where(
            Document.source_id == source.id,
            Document.external_id == item.external_id,
        )
    )
    title = f"{item.event_type}: {item.repository_full_name or organization}"
    if document is not None:
        document.url = item.repository_url or source_url
        document.title = title
        document.raw_text = raw_text
        document.published_at = item.occurred_at
        document.collected_at = observation_time
        document.content_hash = _content_hash(raw_text)
        return False
    document = Document(
        company_id=company.id,
        source_id=source.id,
        external_id=item.external_id,
        url=item.repository_url or source_url,
        title=title,
        raw_text=raw_text,
        published_at=item.occurred_at,
        collected_at=observation_time,
        content_hash=_content_hash(raw_text),
    )
    session.add(document)
    session.flush()
    session.add(
        Event(
            company_id=company.id,
            document_id=document.id,
            event_type=_activity_event_type(item.event_type),
            event_date=item.occurred_at,
            properties={
                "github_event_id": item.external_id,
                "github_event_type": item.event_type,
                "actor": item.actor_login,
                "repository": item.repository_full_name,
                "title": item.repository_full_name or item.event_type,
                "payload": item.payload,
                "source_url": item.repository_url or source_url,
            },
            confidence=0.85,
            extractor_version="github-events-v1",
        )
    )
    return True


def import_github_snapshot(
    session: Session,
    company: Company,
    snapshot: CollectedGitHubRepositories,
    *,
    recalculate_days: int,
) -> GitHubImportResult:
    source = _source(session, company.id, snapshot)
    observation_time = _aware(snapshot.collected_at)
    imported = 0
    duplicates = 0
    releases_imported = 0
    release_duplicates = 0
    activities_imported = 0
    activity_duplicates = 0
    unavailable = 0
    reappeared = 0
    events_created = 0
    repositories: list[GitHubRepository] = []
    observed_github_ids: set[int] = set()

    for item in snapshot.repositories:
        observed_github_ids.add(item.github_id)
        repository = session.scalar(
            select(GitHubRepository).where(GitHubRepository.github_id == item.github_id)
        )
        if repository is not None and repository.company_id != company.id:
            raise ValueError(
                f"GitHub repository {item.github_id} already belongs to company "
                f"{repository.company_id}"
            )
        raw_text = _raw_text(item)
        content_hash = _content_hash(raw_text)
        if repository is None:
            document = Document(
                company_id=company.id,
                source_id=source.id,
                external_id=str(item.github_id),
                url=item.html_url,
                title=item.full_name,
                raw_text=raw_text,
                published_at=item.repository_created_at,
                collected_at=observation_time,
                content_hash=content_hash,
            )
            session.add(document)
            session.flush()
            repository = GitHubRepository(
                company_id=company.id,
                document_id=document.id,
                github_id=item.github_id,
                organization=item.organization,
                name=item.name,
                full_name=item.full_name,
                description=item.description,
                html_url=item.html_url,
                default_branch=item.default_branch,
                primary_language=item.primary_language,
                languages=item.languages,
                topics=item.topics,
                stars=item.stars,
                forks=item.forks,
                open_issues=item.open_issues,
                is_fork=item.is_fork,
                is_archived=item.is_archived,
                license_spdx=item.license_spdx,
                repository_created_at=item.repository_created_at,
                repository_updated_at=item.repository_updated_at,
                pushed_at=item.pushed_at,
                first_seen_at=observation_time,
                last_seen_at=observation_time,
                status="archived" if item.is_archived else "active",
            )
            session.add(repository)
            session.flush()
            session.add(
                _event(
                    repository,
                    event_type="repository_created",
                    event_date=item.repository_created_at,
                )
            )
            imported += 1
            events_created += 1
        else:
            duplicates += 1
            document = repository.document
            was_archived = repository.is_archived
            was_unavailable = repository.status == "unavailable"
            document.source_id = source.id
            document.company_id = company.id
            document.url = item.html_url
            document.title = item.full_name
            document.raw_text = raw_text
            document.published_at = item.repository_created_at
            document.collected_at = observation_time
            document.content_hash = content_hash
            _update_repository(repository, item, observation_time)
            repository.status = "archived" if item.is_archived else "active"
            if not was_archived and item.is_archived:
                session.add(
                    _event(
                        repository,
                        event_type="repository_archived",
                        event_date=observation_time,
                    )
                )
                events_created += 1
            if was_unavailable:
                session.add(
                    _event(
                        repository,
                        event_type="repository_reappeared",
                        event_date=observation_time,
                    )
                )
                reappeared += 1
                events_created += 1
        repositories.append(repository)

    for release in snapshot.releases:
        if release.is_draft:
            continue
        if _import_release(session, company, release, observation_time):
            releases_imported += 1
            events_created += 1
        else:
            release_duplicates += 1

    for activity in snapshot.activities:
        if _import_activity(
            session,
            company,
            snapshot.organization,
            activity,
            observation_time,
        ):
            activities_imported += 1
            events_created += 1
        else:
            activity_duplicates += 1

    if snapshot.complete_snapshot:
        known_repositories = session.scalars(
            select(GitHubRepository).where(
                GitHubRepository.company_id == company.id,
                GitHubRepository.organization == snapshot.organization,
                GitHubRepository.status != "unavailable",
            )
        )
        for repository in known_repositories:
            if repository.github_id in observed_github_ids:
                continue
            repository.status = "unavailable"
            repository.last_seen_at = observation_time
            session.add(
                _event(
                    repository,
                    event_type="repository_unavailable",
                    event_date=observation_time,
                )
            )
            unavailable += 1
            events_created += 1

    session.flush()
    intelligence = recalculate_github_intelligence(
        session,
        company.id,
        days=recalculate_days,
    )
    return GitHubImportResult(
        received=len(snapshot.repositories),
        imported=imported,
        duplicates=duplicates,
        releases_imported=releases_imported,
        release_duplicates=release_duplicates,
        activities_imported=activities_imported,
        activity_duplicates=activity_duplicates,
        unavailable=unavailable,
        reappeared=reappeared,
        events_created=events_created,
        signals_created=intelligence.signals_created,
        hypotheses_created=intelligence.hypotheses_created,
        repositories=repositories,
    )

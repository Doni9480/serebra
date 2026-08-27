import asyncio
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

import httpx

from backend.collectors.greenhouse import CollectorError
from backend.schemas.vacancy import SourceInput

GITHUB_API_ROOT = "https://api.github.com"


@dataclass(frozen=True)
class GitHubRepositorySnapshot:
    github_id: int
    organization: str
    name: str
    full_name: str
    description: str | None
    html_url: str
    default_branch: str | None
    primary_language: str | None
    languages: dict[str, int]
    topics: list[str]
    stars: int
    forks: int
    open_issues: int
    is_fork: bool
    is_archived: bool
    license_spdx: str | None
    repository_created_at: datetime
    repository_updated_at: datetime
    pushed_at: datetime | None
    raw: dict[str, Any]


@dataclass(frozen=True)
class GitHubReleaseSnapshot:
    github_id: int
    repository_github_id: int
    repository_full_name: str
    tag_name: str
    name: str | None
    body: str | None
    html_url: str
    author_login: str | None
    is_draft: bool
    is_prerelease: bool
    created_at: datetime
    published_at: datetime
    raw: dict[str, Any]


@dataclass(frozen=True)
class GitHubActivitySnapshot:
    external_id: str
    event_type: str
    actor_login: str | None
    repository_full_name: str | None
    repository_url: str | None
    occurred_at: datetime
    payload: dict[str, Any]
    raw: dict[str, Any]


@dataclass(frozen=True)
class CollectedGitHubRepositories:
    organization: str
    source: SourceInput
    repositories: list[GitHubRepositorySnapshot]
    collected_at: datetime
    complete_snapshot: bool
    pages_loaded: int
    languages_loaded: int
    languages_failed: int
    releases: tuple[GitHubReleaseSnapshot, ...] = ()
    activities: tuple[GitHubActivitySnapshot, ...] = ()
    releases_loaded: int = 0
    release_requests_failed: int = 0
    activities_loaded: int = 0
    activity_requests_failed: int = 0


def _datetime(value: Any, *, field: str, required: bool = True) -> datetime | None:
    if value in (None, ""):
        if required:
            raise CollectorError(f"GitHub repository is missing {field}")
        return None
    try:
        parsed = datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError as exc:
        raise CollectorError(f"GitHub returned invalid {field}") from exc
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def _integer(value: Any) -> int:
    return int(value) if isinstance(value, int | float) else 0


def _repository(
    raw: dict[str, Any],
    organization: str,
    languages: dict[str, int],
) -> GitHubRepositorySnapshot:
    license_value = raw.get("license")
    license_spdx = license_value.get("spdx_id") if isinstance(license_value, dict) else None
    topics = raw.get("topics")
    created_at = _datetime(raw.get("created_at"), field="created_at")
    updated_at = _datetime(raw.get("updated_at"), field="updated_at")
    github_id = raw.get("id")
    name = raw.get("name")
    full_name = raw.get("full_name")
    html_url = raw.get("html_url")
    if not isinstance(github_id, int) or not all(
        isinstance(value, str) and value for value in (name, full_name, html_url)
    ):
        raise CollectorError("GitHub returned an incomplete repository object")
    enriched_raw = {**raw, "_serebra_languages": languages}
    return GitHubRepositorySnapshot(
        github_id=github_id,
        organization=organization,
        name=name,
        full_name=full_name,
        description=str(raw["description"]) if raw.get("description") else None,
        html_url=html_url,
        default_branch=str(raw["default_branch"]) if raw.get("default_branch") else None,
        primary_language=str(raw["language"]) if raw.get("language") else None,
        languages=languages,
        topics=[str(item) for item in topics] if isinstance(topics, list) else [],
        stars=_integer(raw.get("stargazers_count")),
        forks=_integer(raw.get("forks_count")),
        open_issues=_integer(raw.get("open_issues_count")),
        is_fork=bool(raw.get("fork")),
        is_archived=bool(raw.get("archived")),
        license_spdx=str(license_spdx) if license_spdx else None,
        repository_created_at=created_at,
        repository_updated_at=updated_at,
        pushed_at=_datetime(raw.get("pushed_at"), field="pushed_at", required=False),
        raw=enriched_raw,
    )


def _release(raw: dict[str, Any], repository: dict[str, Any]) -> GitHubReleaseSnapshot:
    github_id = raw.get("id")
    repository_id = repository.get("id")
    full_name = repository.get("full_name")
    tag_name = raw.get("tag_name")
    html_url = raw.get("html_url")
    if not isinstance(github_id, int) or not isinstance(repository_id, int):
        raise CollectorError("GitHub returned an incomplete release object")
    if not all(isinstance(value, str) and value for value in (full_name, tag_name, html_url)):
        raise CollectorError("GitHub returned an incomplete release object")
    author = raw.get("author")
    created_at = _datetime(raw.get("created_at"), field="release.created_at")
    published_at = _datetime(
        raw.get("published_at") or raw.get("created_at"),
        field="release.published_at",
    )
    return GitHubReleaseSnapshot(
        github_id=github_id,
        repository_github_id=repository_id,
        repository_full_name=full_name,
        tag_name=tag_name,
        name=str(raw["name"]) if raw.get("name") else None,
        body=str(raw["body"]) if raw.get("body") else None,
        html_url=html_url,
        author_login=str(author["login"])
        if isinstance(author, dict) and author.get("login")
        else None,
        is_draft=bool(raw.get("draft")),
        is_prerelease=bool(raw.get("prerelease")),
        created_at=created_at,
        published_at=published_at,
        raw=raw,
    )


def _activity(raw: dict[str, Any]) -> GitHubActivitySnapshot:
    external_id = raw.get("id")
    event_type = raw.get("type")
    if not all(isinstance(value, str) and value for value in (external_id, event_type)):
        raise CollectorError("GitHub returned an incomplete activity object")
    actor = raw.get("actor")
    repository = raw.get("repo")
    repository_full_name = repository.get("name") if isinstance(repository, dict) else None
    repository_url = (
        f"https://github.com/{repository_full_name}"
        if isinstance(repository_full_name, str) and repository_full_name
        else None
    )
    payload = raw.get("payload")
    return GitHubActivitySnapshot(
        external_id=external_id,
        event_type=event_type,
        actor_login=str(actor["login"]) if isinstance(actor, dict) and actor.get("login") else None,
        repository_full_name=str(repository_full_name) if repository_full_name else None,
        repository_url=repository_url,
        occurred_at=_datetime(raw.get("created_at"), field="activity.created_at"),
        payload=payload if isinstance(payload, dict) else {},
        raw=raw,
    )


async def collect_github_repositories(
    organization: str,
    *,
    max_repositories: int = 500,
    include_languages: bool = True,
    include_releases: bool = True,
    include_events: bool = True,
    max_releases_per_repository: int = 20,
    max_events: int = 100,
    language_concurrency: int = 5,
    timeout_seconds: float = 20,
    api_version: str = "2026-03-10",
    token: str | None = None,
    client: httpx.AsyncClient | None = None,
) -> CollectedGitHubRepositories:
    if not 1 <= max_repositories <= 5000:
        raise ValueError("max_repositories must be between 1 and 5000")
    if not 1 <= language_concurrency <= 20:
        raise ValueError("language_concurrency must be between 1 and 20")
    if not 1 <= max_releases_per_repository <= 100:
        raise ValueError("max_releases_per_repository must be between 1 and 100")
    if not 1 <= max_events <= 100:
        raise ValueError("max_events must be between 1 and 100")
    organization = organization.strip().lower()
    if not organization:
        raise ValueError("organization is required")

    async def collect(active_client: httpx.AsyncClient) -> CollectedGitHubRepositories:
        raw_repositories: list[dict[str, Any]] = []
        page = 1
        pages_loaded = 0
        complete_snapshot = False
        while len(raw_repositories) < max_repositories:
            per_page = min(100, max_repositories - len(raw_repositories))
            try:
                response = await active_client.get(
                    f"{GITHUB_API_ROOT}/orgs/{organization}/repos",
                    params={
                        "type": "public",
                        "sort": "created",
                        "direction": "desc",
                        "per_page": per_page,
                        "page": page,
                    },
                )
                response.raise_for_status()
                payload = response.json()
            except (httpx.HTTPError, ValueError) as exc:
                raise CollectorError(f"GitHub repository request failed: {exc}") from exc
            if not isinstance(payload, list):
                raise CollectorError("GitHub repository response is not a list")
            pages_loaded += 1
            page_items = [item for item in payload if isinstance(item, dict)]
            raw_repositories.extend(page_items)
            if len(payload) < per_page:
                complete_snapshot = True
                break
            page += 1

        languages_by_id: dict[int, dict[str, int]] = {}
        languages_loaded = 0
        languages_failed = 0
        if include_languages:
            semaphore = asyncio.Semaphore(language_concurrency)

            async def load_languages(
                raw: dict[str, Any],
            ) -> tuple[int | None, dict[str, int] | None]:
                repository_id = raw.get("id")
                languages_url = raw.get("languages_url")
                if not isinstance(repository_id, int) or not isinstance(languages_url, str):
                    return None, None
                try:
                    async with semaphore:
                        response = await active_client.get(languages_url)
                        response.raise_for_status()
                        payload = response.json()
                except (httpx.HTTPError, ValueError):
                    return repository_id, None
                if not isinstance(payload, dict):
                    return repository_id, None
                return repository_id, {
                    str(name): _integer(size)
                    for name, size in payload.items()
                    if _integer(size) >= 0
                }

            language_results = await asyncio.gather(
                *(load_languages(raw) for raw in raw_repositories)
            )
            for repository_id, languages in language_results:
                if repository_id is None:
                    languages_failed += 1
                elif languages is None:
                    languages_failed += 1
                else:
                    languages_by_id[repository_id] = languages
                    languages_loaded += 1

        repositories = [
            _repository(raw, organization, languages_by_id.get(raw.get("id"), {}))
            for raw in raw_repositories
        ]

        releases: list[GitHubReleaseSnapshot] = []
        release_requests_failed = 0
        if include_releases:
            semaphore = asyncio.Semaphore(language_concurrency)

            async def load_releases(
                raw: dict[str, Any],
            ) -> tuple[list[GitHubReleaseSnapshot] | None, bool]:
                full_name = raw.get("full_name")
                if not isinstance(full_name, str) or not full_name:
                    return None, False
                try:
                    async with semaphore:
                        response = await active_client.get(
                            f"{GITHUB_API_ROOT}/repos/{full_name}/releases",
                            params={"per_page": max_releases_per_repository, "page": 1},
                        )
                        response.raise_for_status()
                        payload = response.json()
                except (httpx.HTTPError, ValueError):
                    return None, False
                if not isinstance(payload, list):
                    return None, False
                values = []
                for item in payload:
                    if not isinstance(item, dict):
                        continue
                    try:
                        values.append(_release(item, raw))
                    except CollectorError:
                        continue
                return values, True

            release_results = await asyncio.gather(
                *(load_releases(raw) for raw in raw_repositories if not raw.get("fork"))
            )
            for values, success in release_results:
                if not success or values is None:
                    release_requests_failed += 1
                else:
                    releases.extend(values)

        activities: list[GitHubActivitySnapshot] = []
        activity_requests_failed = 0
        if include_events:
            try:
                response = await active_client.get(
                    f"{GITHUB_API_ROOT}/orgs/{organization}/events",
                    params={"per_page": max_events, "page": 1},
                )
                response.raise_for_status()
                payload = response.json()
            except (httpx.HTTPError, ValueError):
                activity_requests_failed = 1
            else:
                if not isinstance(payload, list):
                    activity_requests_failed = 1
                else:
                    for item in payload:
                        if not isinstance(item, dict):
                            continue
                        try:
                            activities.append(_activity(item))
                        except CollectorError:
                            continue

        return CollectedGitHubRepositories(
            organization=organization,
            source=SourceInput(
                platform="GitHub",
                url=f"{GITHUB_API_ROOT}/orgs/{organization}/repos",
            ),
            repositories=repositories,
            collected_at=datetime.now(UTC),
            complete_snapshot=complete_snapshot,
            pages_loaded=pages_loaded,
            languages_loaded=languages_loaded,
            languages_failed=languages_failed,
            releases=tuple(releases),
            activities=tuple(activities),
            releases_loaded=len(releases),
            release_requests_failed=release_requests_failed,
            activities_loaded=len(activities),
            activity_requests_failed=activity_requests_failed,
        )

    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "Serebra-Intelligence/0.1",
        "X-GitHub-Api-Version": api_version,
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if client is not None:
        return await collect(client)
    async with httpx.AsyncClient(
        timeout=timeout_seconds,
        follow_redirects=True,
        headers=headers,
    ) as owned_client:
        return await collect(owned_client)

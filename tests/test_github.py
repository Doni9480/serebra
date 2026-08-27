import asyncio
from datetime import UTC, datetime, timedelta

import httpx
from sqlalchemy import func, select

from backend.api.routes import companies as company_routes
from backend.collectors.github import (
    CollectedGitHubRepositories,
    GitHubActivitySnapshot,
    GitHubReleaseSnapshot,
    GitHubRepositorySnapshot,
    collect_github_repositories,
)
from backend.db.models import Company, Document, Event, GitHubRepository, Signal
from backend.schemas.vacancy import SourceInput
from backend.services.github_ingestion import import_github_snapshot


def _raw_repository(
    repository_id: int,
    name: str,
    created_at: datetime,
    *,
    language: str = "Python",
    topics: list[str] | None = None,
) -> dict:
    timestamp = created_at.isoformat().replace("+00:00", "Z")
    return {
        "id": repository_id,
        "name": name,
        "full_name": f"acme/{name}",
        "description": f"Public source for {name}",
        "html_url": f"https://github.com/acme/{name}",
        "languages_url": f"https://api.github.com/repos/acme/{name}/languages",
        "default_branch": "main",
        "language": language,
        "topics": topics or [],
        "stargazers_count": 10,
        "forks_count": 2,
        "open_issues_count": 1,
        "fork": False,
        "archived": False,
        "license": {"spdx_id": "Apache-2.0"},
        "created_at": timestamp,
        "updated_at": timestamp,
        "pushed_at": timestamp,
    }


def _snapshot_repository(raw: dict, languages: dict[str, int]) -> GitHubRepositorySnapshot:
    created_at = datetime.fromisoformat(raw["created_at"].replace("Z", "+00:00"))
    return GitHubRepositorySnapshot(
        github_id=raw["id"],
        organization="acme",
        name=raw["name"],
        full_name=raw["full_name"],
        description=raw["description"],
        html_url=raw["html_url"],
        default_branch=raw["default_branch"],
        primary_language=raw["language"],
        languages=languages,
        topics=raw["topics"],
        stars=raw["stargazers_count"],
        forks=raw["forks_count"],
        open_issues=raw["open_issues_count"],
        is_fork=raw["fork"],
        is_archived=raw["archived"],
        license_spdx=raw["license"]["spdx_id"],
        repository_created_at=created_at,
        repository_updated_at=created_at,
        pushed_at=created_at,
        raw={**raw, "_serebra_languages": languages},
    )


def _raw_release(release_id: int, repository: str, published_at: datetime) -> dict:
    timestamp = published_at.isoformat().replace("+00:00", "Z")
    return {
        "id": release_id,
        "tag_name": f"v{release_id}",
        "name": f"Release {release_id}",
        "body": "Public release notes",
        "html_url": f"https://github.com/acme/{repository}/releases/tag/v{release_id}",
        "author": {"login": "release-bot"},
        "draft": False,
        "prerelease": False,
        "created_at": timestamp,
        "published_at": timestamp,
    }


def _activity(event_id: str, repository: str, occurred_at: datetime) -> dict:
    return {
        "id": event_id,
        "type": "PushEvent",
        "actor": {"login": "acme-bot"},
        "repo": {"name": f"acme/{repository}"},
        "payload": {"size": 2},
        "created_at": occurred_at.isoformat().replace("+00:00", "Z"),
    }


def test_github_collector_loads_public_repositories_and_languages():
    observed_at = datetime(2026, 8, 27, 10, tzinfo=UTC)
    raw_repositories = [
        _raw_repository(101, "inference", observed_at, topics=["ai", "inference"]),
        _raw_repository(102, "platform", observed_at - timedelta(days=1)),
    ]

    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/orgs/acme/repos":
            assert request.url.params["type"] == "public"
            assert request.url.params["sort"] == "created"
            return httpx.Response(200, json=raw_repositories)
        if request.url.path.endswith("/inference/languages"):
            return httpx.Response(200, json={"Python": 900, "C++": 100})
        if request.url.path.endswith("/platform/languages"):
            return httpx.Response(200, json={"Go": 700})
        if request.url.path == "/repos/acme/inference/releases":
            return httpx.Response(200, json=[_raw_release(301, "inference", observed_at)])
        if request.url.path == "/repos/acme/platform/releases":
            return httpx.Response(200, json=[])
        if request.url.path == "/orgs/acme/events":
            return httpx.Response(200, json=[_activity("event-1", "inference", observed_at)])
        return httpx.Response(404)

    async def collect():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await collect_github_repositories(
                "Acme",
                max_repositories=10,
                client=client,
            )

    snapshot = asyncio.run(collect())
    assert snapshot.organization == "acme"
    assert snapshot.complete_snapshot is True
    assert snapshot.pages_loaded == 1
    assert snapshot.languages_loaded == 2
    assert snapshot.languages_failed == 0
    assert snapshot.repositories[0].languages == {"Python": 900, "C++": 100}
    assert snapshot.repositories[0].raw["_serebra_languages"]["Python"] == 900
    assert snapshot.releases_loaded == 1
    assert snapshot.release_requests_failed == 0
    assert snapshot.releases[0].tag_name == "v301"
    assert snapshot.activities_loaded == 1
    assert snapshot.activity_requests_failed == 0
    assert snapshot.activities[0].event_type == "PushEvent"


def test_github_api_persists_facts_and_builds_cross_source_evidence(
    client, db_session, monkeypatch
):
    company_id = client.post(
        "/api/v1/companies",
        json={"name": "Acme GitHub", "domain": "acme-github.example"},
    ).json()["id"]
    anchor = datetime(2026, 8, 27, 10, tzinfo=UTC)
    vacancies = [
        {
            "external_id": f"ml-{index}",
            "title": "Machine Learning Engineer",
            "description": "Python, PyTorch, inference and CUDA",
            "url": f"https://jobs.example.test/ml-{index}",
            "published_at": (anchor - timedelta(days=index)).isoformat(),
        }
        for index in (1, 2)
    ]
    vacancy_import = client.post(
        f"/api/v1/companies/{company_id}/vacancies/import",
        json={
            "source": {
                "platform": "Careers",
                "url": "https://jobs.example.test",
            },
            "vacancies": vacancies,
            "recalculate_days": 60,
        },
    )
    assert vacancy_import.status_code == 201, vacancy_import.text

    raw_repositories = [
        _raw_repository(201, "legacy", anchor - timedelta(days=90)),
        _raw_repository(202, "ai-inference", anchor - timedelta(days=20), topics=["ai"]),
        _raw_repository(203, "rag-platform", anchor - timedelta(days=10), topics=["rag", "llm"]),
        _raw_repository(204, "python-sdk", anchor),
    ]
    repositories = [_snapshot_repository(raw, {"Python": 1000}) for raw in raw_repositories]
    releases = tuple(
        GitHubReleaseSnapshot(
            github_id=release_id,
            repository_github_id=202,
            repository_full_name="acme/ai-inference",
            tag_name=f"v{release_id}",
            name=f"Release {release_id}",
            body="Public release notes",
            html_url=f"https://github.com/acme/ai-inference/releases/tag/v{release_id}",
            author_login="release-bot",
            is_draft=False,
            is_prerelease=False,
            created_at=anchor - timedelta(days=days),
            published_at=anchor - timedelta(days=days),
            raw=_raw_release(release_id, "ai-inference", anchor - timedelta(days=days)),
        )
        for release_id, days in ((301, 2), (302, 1))
    )
    activities = tuple(
        GitHubActivitySnapshot(
            external_id=f"push-{index}",
            event_type="PushEvent",
            actor_login="acme-bot",
            repository_full_name="acme/ai-inference",
            repository_url="https://github.com/acme/ai-inference",
            occurred_at=anchor - timedelta(hours=index),
            payload={"size": 2},
            raw=_activity(f"push-{index}", "ai-inference", anchor - timedelta(hours=index)),
        )
        for index in (1, 2)
    )
    snapshot = CollectedGitHubRepositories(
        organization="acme",
        source=SourceInput(
            platform="GitHub",
            url="https://api.github.com/orgs/acme/repos",
        ),
        repositories=repositories,
        collected_at=anchor,
        complete_snapshot=True,
        pages_loaded=1,
        languages_loaded=4,
        languages_failed=0,
        releases=releases,
        activities=activities,
        releases_loaded=2,
        activities_loaded=2,
    )

    async def fake_collector(*_args, **_kwargs):
        return snapshot

    monkeypatch.setattr(company_routes, "collect_github_repositories", fake_collector)
    response = client.post(
        f"/api/v1/companies/{company_id}/collectors/github",
        json={
            "organization": "acme",
            "max_repositories": 100,
            "recalculate_days": 60,
        },
    )
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["received"] == 4
    assert payload["imported"] == 4
    assert payload["languages_loaded"] == 4
    assert payload["releases_imported"] == 2
    assert payload["activities_imported"] == 2
    assert len(payload["repositories"]) == 4

    assert db_session.scalar(select(func.count()).select_from(GitHubRepository)) == 4
    github_document = db_session.scalar(select(Document).where(Document.external_id == "202"))
    assert '"_serebra_languages":{"Python":1000}' in github_document.raw_text
    event_types = set(
        db_session.scalars(select(Event.event_type).where(Event.company_id == company_id))
    )
    assert "repository_created" in event_types
    assert {"github_release", "github_push"}.issubset(event_types)

    signals = list(db_session.scalars(select(Signal).where(Signal.company_id == company_id)))
    signal_types = {signal.signal_type for signal in signals}
    assert "AI_HIRING_GROWTH" in signal_types
    assert "GITHUB_REPOSITORY_GROWTH" in signal_types
    assert "GITHUB_LANGUAGE_GROWTH" in signal_types
    assert "GITHUB_AI_ACTIVITY" in signal_types
    assert "GITHUB_RELEASE_GROWTH" in signal_types
    assert "GITHUB_PUSH_ACTIVITY_GROWTH" in signal_types

    hypotheses = client.get(f"/api/v1/companies/{company_id}/hypotheses").json()
    ai_hypothesis = next(item for item in hypotheses if "AI / ML" in item["title"])
    source_types = {
        evidence["signal"]["metadata"]["source_type"] for evidence in ai_hypothesis["evidence"]
    }
    assert source_types == {"vacancy", "github"}

    repositories_response = client.get(f"/api/v1/companies/{company_id}/github/repositories")
    assert repositories_response.status_code == 200
    assert len(repositories_response.json()) == 4
    technologies = client.get(f"/api/v1/companies/{company_id}/github/technologies?days=60").json()
    assert technologies[0]["language"] == "Python"
    assert technologies[0]["current_count"] == 3

    duplicate = client.post(
        f"/api/v1/companies/{company_id}/collectors/github",
        json={"organization": "acme", "recalculate_days": 60},
    )
    assert duplicate.status_code == 200
    assert duplicate.json()["imported"] == 0
    assert duplicate.json()["duplicates"] == 4
    assert duplicate.json()["release_duplicates"] == 2
    assert duplicate.json()["activity_duplicates"] == 2

    company = db_session.get(Company, company_id)
    reduced_snapshot = CollectedGitHubRepositories(
        **{
            **snapshot.__dict__,
            "repositories": repositories[:-1],
            "collected_at": anchor + timedelta(days=1),
        }
    )
    removed = import_github_snapshot(
        db_session,
        company,
        reduced_snapshot,
        recalculate_days=60,
    )
    assert removed.unavailable == 1
    restored = import_github_snapshot(
        db_session,
        company,
        CollectedGitHubRepositories(
            **{**snapshot.__dict__, "collected_at": anchor + timedelta(days=2)}
        ),
        recalculate_days=60,
    )
    assert restored.reappeared == 1

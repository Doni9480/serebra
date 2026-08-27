import asyncio
from datetime import UTC, datetime

import httpx
import pytest

from backend.collectors.greenhouse import CollectorError, collect_greenhouse


def test_greenhouse_collector_maps_complete_public_snapshot():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v1/boards/acme/jobs"
        assert request.url.params["content"] == "true"
        return httpx.Response(
            200,
            json={
                "jobs": [
                    {
                        "id": 127817,
                        "title": "Senior ML Engineer",
                        "updated_at": "2026-08-20T10:55:28Z",
                        "location": {"name": "Remote — Europe"},
                        "absolute_url": "https://job-boards.greenhouse.io/acme/jobs/127817",
                        "content": "&lt;p&gt;Build with Python &amp;amp; PyTorch.&lt;/p&gt;",
                        "departments": [{"id": 1, "name": "AI Platform"}],
                        "offices": [],
                    }
                ],
                "meta": {"total": 1},
            },
        )

    async def collect():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await collect_greenhouse("acme", client=client)

    snapshot = asyncio.run(collect())
    vacancy = snapshot.vacancies[0]
    assert snapshot.source.platform == "Greenhouse"
    assert snapshot.source.url.endswith("/acme/jobs")
    assert vacancy.external_id == "127817"
    assert vacancy.department == "AI Platform"
    assert vacancy.description == "Build with Python & PyTorch."
    assert vacancy.published_at == datetime(2026, 8, 20, 10, 55, 28, tzinfo=UTC)


def test_greenhouse_collector_rejects_incomplete_snapshot():
    def handler(_: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"jobs": [], "meta": {"total": 2}})

    async def collect():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await collect_greenhouse("acme", client=client)

    with pytest.raises(CollectorError, match="incomplete"):
        asyncio.run(collect())

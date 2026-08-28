import asyncio
from datetime import UTC, datetime, timedelta

import httpx
import pytest
from sqlalchemy import func, select

from backend.api.routes import companies as company_routes
from backend.collectors.web_feed import (
    CollectedWebFeed,
    WebPublicationSnapshot,
    collect_web_feed,
    parse_web_feed,
)
from backend.db.models import Document, Event, Signal, WebPublication

RSS = b"""<?xml version="1.0" encoding="UTF-8"?>
<rss version="2.0" xmlns:content="http://purl.org/rss/1.0/modules/content/">
  <channel>
    <title>Acme Engineering</title>
    <link>https://engineering.example.test/</link>
    <item>
      <guid>post-2</guid>
      <title>Serving PyTorch models</title>
      <link>https://engineering.example.test/pytorch</link>
      <description><![CDATA[<p>How we run <b>machine learning</b> inference.</p>]]></description>
      <content:encoded><![CDATA[<p>Python, PyTorch and CUDA in production.</p>]]></content:encoded>
      <category>AI</category>
      <pubDate>Thu, 27 Aug 2026 10:00:00 GMT</pubDate>
    </item>
    <item>
      <guid>post-1</guid>
      <title>Platform update</title>
      <link>/platform</link>
      <description>New Kubernetes platform.</description>
    </item>
  </channel>
</rss>
"""


def _publication(
    external_id: str,
    title: str,
    published_at: datetime,
    *,
    content: str,
) -> WebPublicationSnapshot:
    return WebPublicationSnapshot(
        external_id=external_id,
        title=title,
        url=f"https://engineering.example.test/{external_id}",
        author="Acme Engineering",
        summary=content,
        content=content,
        categories=["Engineering"],
        published_at=published_at,
        date_is_inferred=False,
        raw_xml=f"<entry><id>{external_id}</id><content>{content}</content></entry>",
    )


def test_rss_collector_parses_content_and_inferred_dates():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url == "https://engineering.example.test/feed.xml"
        return httpx.Response(200, content=RSS)

    async def collect():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await collect_web_feed(
                "https://engineering.example.test/feed.xml",
                source_kind="engineering_blog",
                client=client,
            )

    snapshot = asyncio.run(collect())
    assert snapshot.feed_format == "rss"
    assert snapshot.platform == "Acme Engineering"
    assert snapshot.site_url == "https://engineering.example.test/"
    assert len(snapshot.publications) == 2
    assert snapshot.publications[0].external_id == "post-2"
    assert snapshot.publications[0].content == "Python, PyTorch and CUDA in production."
    assert snapshot.publications[0].categories == ["AI"]
    assert snapshot.publications[0].date_is_inferred is False
    assert snapshot.publications[1].url == "https://engineering.example.test/platform"
    assert snapshot.publications[1].date_is_inferred is True


def test_atom_parser_and_collector_url_safety():
    collected_at = datetime(2026, 8, 28, 12, tzinfo=UTC)
    atom = b"""<feed xmlns="http://www.w3.org/2005/Atom">
      <title>Acme Newsroom</title>
      <link rel="alternate" href="https://acme.example.test/news" />
      <entry>
        <id>release-1</id>
        <title>Acme launches a new API</title>
        <link href="https://acme.example.test/news/api" />
        <updated>2026-08-28T08:30:00Z</updated>
        <author><name>Acme</name></author>
        <summary>Official product announcement</summary>
        <category term="Product" />
      </entry>
    </feed>"""
    snapshot = parse_web_feed(
        atom,
        feed_url="https://acme.example.test/feed.atom",
        source_kind="official_website",
        collected_at=collected_at,
        max_entries=20,
    )
    assert snapshot.feed_format == "atom"
    assert snapshot.publications[0].author == "Acme"
    assert snapshot.publications[0].categories == ["Product"]
    assert snapshot.publications[0].published_at == datetime(2026, 8, 28, 8, 30, tzinfo=UTC)

    with pytest.raises(ValueError, match="public host"):
        asyncio.run(
            collect_web_feed(
                "http://127.0.0.1/feed.xml",
                source_kind="official_website",
            )
        )


def test_web_feed_api_persists_publications_and_cross_source_evidence(
    client, db_session, monkeypatch
):
    company_id = client.post(
        "/api/v1/companies",
        json={"name": "Acme Publications", "domain": "acme-publications.example"},
    ).json()["id"]
    anchor = datetime(2026, 8, 28, 10, tzinfo=UTC)
    vacancies = [
        {
            "external_id": f"ml-{index}",
            "title": "Machine Learning Engineer",
            "description": "Python and PyTorch inference",
            "url": f"https://jobs.example.test/ml-{index}",
            "published_at": (anchor - timedelta(days=index)).isoformat(),
        }
        for index in (1, 2)
    ]
    response = client.post(
        f"/api/v1/companies/{company_id}/vacancies/import",
        json={
            "source": {"platform": "Careers", "url": "https://jobs.example.test"},
            "vacancies": vacancies,
            "recalculate_days": 60,
        },
    )
    assert response.status_code == 201, response.text

    snapshot = CollectedWebFeed(
        source_kind="engineering_blog",
        feed_url="https://engineering.example.test/feed.xml",
        platform="Acme Engineering",
        site_url="https://engineering.example.test/",
        feed_format="rss",
        publications=[
            _publication(
                "legacy",
                "Platform history",
                anchor - timedelta(days=90),
                content="A retrospective on platform operations.",
            ),
            _publication(
                "ai-1",
                "PyTorch inference at Acme",
                anchor - timedelta(days=2),
                content="Machine learning with Python, PyTorch and CUDA.",
            ),
            _publication(
                "ai-2",
                "Scaling our AI platform",
                anchor - timedelta(days=1),
                content="Generative AI inference with Python and PyTorch.",
            ),
        ],
        collected_at=anchor,
        truncated=False,
    )

    async def fake_collector(*_args, **_kwargs):
        return snapshot

    monkeypatch.setattr(company_routes, "collect_web_feed", fake_collector)
    collected = client.post(
        f"/api/v1/companies/{company_id}/collectors/web-feed",
        json={
            "feed_url": snapshot.feed_url,
            "source_kind": "engineering_blog",
            "recalculate_days": 60,
        },
    )
    assert collected.status_code == 200, collected.text
    payload = collected.json()
    assert payload["feed_format"] == "rss"
    assert payload["received"] == 3
    assert payload["imported"] == 3
    assert payload["events_created"] == 3
    ai_publication = next(
        item for item in payload["publications"] if item["title"] == "PyTorch inference at Acme"
    )
    assert {"AI / ML", "PyTorch", "Python"}.issubset(ai_publication["topics"])

    assert db_session.scalar(select(func.count()).select_from(WebPublication)) == 3
    document = db_session.scalar(select(Document).where(Document.external_id == "ai-1"))
    assert document is not None
    assert document.raw_text.startswith("<entry>")
    event_types = set(
        db_session.scalars(select(Event.event_type).where(Event.company_id == company_id))
    )
    assert "engineering_blog_publication" in event_types

    signals = list(db_session.scalars(select(Signal).where(Signal.company_id == company_id)))
    signal_types = {item.signal_type for item in signals}
    assert "PUBLICATION_ACTIVITY_GROWTH" in signal_types
    assert "PUBLICATION_AI_ACTIVITY" in signal_types
    assert "PUBLICATION_TECHNOLOGY_GROWTH" in signal_types

    hypotheses = client.get(f"/api/v1/companies/{company_id}/hypotheses").json()
    ai_hypothesis = next(item for item in hypotheses if "AI / ML" in item["title"])
    source_types = {
        evidence["signal"]["metadata"]["source_type"] for evidence in ai_hypothesis["evidence"]
    }
    assert {"vacancy", "engineering_blog"}.issubset(source_types)

    publications = client.get(
        f"/api/v1/companies/{company_id}/publications?source_kind=engineering_blog"
    )
    assert publications.status_code == 200
    assert len(publications.json()) == 3
    assert publications.json()[0]["url"].startswith("https://engineering.example.test/")
    trends = client.get(f"/api/v1/companies/{company_id}/publication-topics?days=60").json()
    pytorch = next(item for item in trends if item["topic"] == "PyTorch")
    assert pytorch["current_count"] == 2
    assert pytorch["previous_count"] == 0
    assert client.get(f"/api/v1/companies/{company_id}").json()["publication_count"] == 3

    duplicate = client.post(
        f"/api/v1/companies/{company_id}/collectors/web-feed",
        json={
            "feed_url": snapshot.feed_url,
            "source_kind": "engineering_blog",
            "recalculate_days": 60,
        },
    )
    assert duplicate.status_code == 200, duplicate.text
    assert duplicate.json()["imported"] == 0
    assert duplicate.json()["duplicates"] == 3

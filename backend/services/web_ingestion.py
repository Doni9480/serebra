import hashlib
import re
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.collectors.web_feed import CollectedWebFeed, WebPublicationSnapshot
from backend.db.models import Company, Document, Event, Source, WebPublication
from backend.services.normalization import extract_skills
from backend.services.web_intelligence import recalculate_publication_intelligence


@dataclass(frozen=True)
class WebFeedImportResult:
    received: int
    imported: int
    duplicates: int
    events_created: int
    signals_created: int
    hypotheses_created: int
    publications: list[WebPublication]


def _aware(value: datetime) -> datetime:
    return value.replace(tzinfo=UTC) if value.tzinfo is None else value.astimezone(UTC)


def _content_hash(raw_text: str) -> str:
    return hashlib.sha256(raw_text.encode()).hexdigest()


def _topics(item: WebPublicationSnapshot) -> list[str]:
    text = "\n".join(
        value
        for value in (item.title, item.summary or "", item.content or "", *item.categories)
        if value
    )
    topics = set(extract_skills(text))
    if re.search(
        r"\b(ai|artificial intelligence|machine learning|deep learning|generative ai)\b",
        text,
        re.IGNORECASE,
    ):
        topics.add("AI / ML")
    return sorted(topics, key=str.casefold)


def _source(session: Session, company_id: int, snapshot: CollectedWebFeed) -> Source:
    source = session.scalar(
        select(Source).where(
            Source.company_id == company_id,
            Source.type == snapshot.source_kind,
            Source.url == snapshot.feed_url,
        )
    )
    if source is not None:
        source.platform = snapshot.platform
        return source
    source = Source(
        company_id=company_id,
        type=snapshot.source_kind,
        platform=snapshot.platform,
        url=snapshot.feed_url,
    )
    session.add(source)
    session.flush()
    return source


def _update_publication(
    publication: WebPublication,
    document: Document,
    item: WebPublicationSnapshot,
    *,
    source: Source,
    observed_at: datetime,
) -> None:
    published_at = publication.published_at if item.date_is_inferred else item.published_at
    date_is_inferred = publication.date_is_inferred if item.date_is_inferred else False
    document.source_id = source.id
    document.url = item.url
    document.title = item.title
    document.raw_text = item.raw_xml
    document.published_at = published_at
    document.collected_at = observed_at
    document.content_hash = _content_hash(item.raw_xml)
    publication.source_kind = source.type
    publication.author = item.author
    publication.summary = item.summary
    publication.content = item.content
    publication.categories = item.categories
    publication.topics = _topics(item)
    publication.published_at = published_at
    publication.date_is_inferred = date_is_inferred
    publication.last_seen_at = observed_at


def import_web_feed(
    session: Session,
    company: Company,
    snapshot: CollectedWebFeed,
    *,
    recalculate_days: int,
) -> WebFeedImportResult:
    source = _source(session, company.id, snapshot)
    observed_at = _aware(snapshot.collected_at)
    imported = 0
    duplicates = 0
    events_created = 0
    publications: list[WebPublication] = []

    for item in snapshot.publications:
        raw_hash = _content_hash(item.raw_xml)
        document = session.scalar(
            select(Document).where(
                Document.source_id == source.id,
                Document.external_id == item.external_id,
            )
        )
        if document is None:
            document = session.scalar(
                select(Document).where(
                    Document.source_id == source.id,
                    Document.content_hash == raw_hash,
                )
            )
        if document is not None:
            publication = document.web_publication
            if publication is None:
                publication = WebPublication(
                    company_id=company.id,
                    document_id=document.id,
                    source_kind=snapshot.source_kind,
                    author=item.author,
                    summary=item.summary,
                    content=item.content,
                    categories=item.categories,
                    topics=_topics(item),
                    published_at=item.published_at,
                    date_is_inferred=item.date_is_inferred,
                    first_seen_at=observed_at,
                    last_seen_at=observed_at,
                )
                session.add(publication)
                session.flush()
            _update_publication(
                publication,
                document,
                item,
                source=source,
                observed_at=observed_at,
            )
            duplicates += 1
            publications.append(publication)
            continue

        document = Document(
            company_id=company.id,
            source_id=source.id,
            external_id=item.external_id,
            url=item.url,
            title=item.title,
            raw_text=item.raw_xml,
            published_at=item.published_at,
            collected_at=observed_at,
            content_hash=raw_hash,
        )
        session.add(document)
        session.flush()
        publication = WebPublication(
            company_id=company.id,
            document_id=document.id,
            source_kind=snapshot.source_kind,
            author=item.author,
            summary=item.summary,
            content=item.content,
            categories=item.categories,
            topics=_topics(item),
            published_at=item.published_at,
            date_is_inferred=item.date_is_inferred,
            first_seen_at=observed_at,
            last_seen_at=observed_at,
        )
        session.add(publication)
        session.flush()
        session.add(
            Event(
                company_id=company.id,
                document_id=document.id,
                event_type=(
                    "engineering_blog_publication"
                    if snapshot.source_kind == "engineering_blog"
                    else "official_website_publication"
                ),
                event_date=item.published_at,
                properties={
                    "publication_id": publication.id,
                    "title": item.title,
                    "author": item.author,
                    "categories": item.categories,
                    "topics": publication.topics,
                    "source_kind": snapshot.source_kind,
                    "source_url": item.url,
                    "date_is_inferred": item.date_is_inferred,
                },
                confidence=0.75 if item.date_is_inferred else 0.95,
                extractor_version="rss-atom-rules-v1",
            )
        )
        imported += 1
        events_created += 1
        publications.append(publication)

    session.flush()
    intelligence = recalculate_publication_intelligence(
        session,
        company.id,
        days=recalculate_days,
    )
    return WebFeedImportResult(
        received=len(snapshot.publications),
        imported=imported,
        duplicates=duplicates,
        events_created=events_created,
        signals_created=intelligence.signals_created,
        hypotheses_created=intelligence.hypotheses_created,
        publications=publications,
    )

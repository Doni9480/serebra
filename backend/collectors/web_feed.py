import asyncio
import hashlib
import ipaddress
import socket
from dataclasses import dataclass
from datetime import UTC, datetime
from email.utils import parsedate_to_datetime
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse
from xml.etree import ElementTree

import httpx

from backend.collectors.greenhouse import CollectorError

ALLOWED_SOURCE_KINDS = {"engineering_blog", "official_website"}
REDIRECT_STATUSES = {301, 302, 303, 307, 308}


@dataclass(frozen=True)
class WebPublicationSnapshot:
    external_id: str
    title: str
    url: str
    author: str | None
    summary: str | None
    content: str | None
    categories: list[str]
    published_at: datetime
    date_is_inferred: bool
    raw_xml: str


@dataclass(frozen=True)
class CollectedWebFeed:
    source_kind: str
    feed_url: str
    platform: str
    site_url: str | None
    feed_format: str
    publications: list[WebPublicationSnapshot]
    collected_at: datetime
    truncated: bool


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.ignored_depth = 0

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.casefold() in {"script", "style"}:
            self.ignored_depth += 1

    def handle_endtag(self, tag: str) -> None:
        if tag.casefold() in {"script", "style"} and self.ignored_depth:
            self.ignored_depth -= 1

    def handle_data(self, data: str) -> None:
        if not self.ignored_depth:
            self.parts.append(data)


def _plain_text(value: str | None) -> str | None:
    if not value:
        return None
    parser = _TextExtractor()
    try:
        parser.feed(value)
        parser.close()
        result = " ".join(" ".join(parser.parts).split())
    except Exception:
        result = " ".join(value.split())
    return result or None


def _local_name(tag: str) -> str:
    return tag.rsplit("}", 1)[-1].rsplit(":", 1)[-1].casefold()


def _children(element: ElementTree.Element, name: str) -> list[ElementTree.Element]:
    expected = name.casefold()
    return [child for child in element if _local_name(child.tag) == expected]


def _child(element: ElementTree.Element, name: str) -> ElementTree.Element | None:
    return next(iter(_children(element, name)), None)


def _element_text(element: ElementTree.Element | None) -> str | None:
    if element is None:
        return None
    return _plain_text("".join(element.itertext()))


def _parse_datetime(value: str | None) -> datetime | None:
    if not value:
        return None
    parsed: datetime | None = None
    try:
        parsed = parsedate_to_datetime(value)
    except (TypeError, ValueError, OverflowError):
        try:
            parsed = datetime.fromisoformat(value.strip().replace("Z", "+00:00"))
        except ValueError:
            return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def _safe_article_url(value: str | None, feed_url: str) -> str:
    if not value:
        return feed_url
    resolved = urljoin(feed_url, value.strip())
    parsed = urlparse(resolved)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        return feed_url
    return resolved


def _external_id(
    supplied: str | None,
    *,
    url: str,
    title: str,
    published_value: str | None,
) -> str:
    if supplied and supplied.strip():
        return supplied.strip()[:255]
    if url:
        return hashlib.sha256(url.encode()).hexdigest()
    stable_value = f"{title}|{published_value or ''}"
    return hashlib.sha256(stable_value.encode()).hexdigest()


def _rss_publication(
    item: ElementTree.Element,
    *,
    feed_url: str,
    collected_at: datetime,
) -> WebPublicationSnapshot | None:
    title = _element_text(_child(item, "title"))
    if not title:
        return None
    link = _element_text(_child(item, "link"))
    url = _safe_article_url(link, feed_url)
    published_value = _element_text(_child(item, "pubdate")) or _element_text(_child(item, "date"))
    published_at = _parse_datetime(published_value)
    date_is_inferred = published_at is None
    summary = _element_text(_child(item, "description"))
    content = _element_text(_child(item, "encoded")) or summary
    categories = list(
        dict.fromkeys(
            value
            for value in (_element_text(child) for child in _children(item, "category"))
            if value
        )
    )
    author = _element_text(_child(item, "creator")) or _element_text(_child(item, "author"))
    guid = _element_text(_child(item, "guid"))
    return WebPublicationSnapshot(
        external_id=_external_id(
            guid,
            url=url if link else "",
            title=title,
            published_value=published_value,
        ),
        title=title,
        url=url,
        author=author,
        summary=summary,
        content=content,
        categories=categories,
        published_at=published_at or collected_at,
        date_is_inferred=date_is_inferred,
        raw_xml=ElementTree.tostring(item, encoding="unicode"),
    )


def _atom_link(element: ElementTree.Element) -> str | None:
    links = _children(element, "link")
    alternate = next(
        (
            child
            for child in links
            if child.attrib.get("rel", "alternate").casefold() == "alternate"
        ),
        None,
    )
    selected = alternate if alternate is not None else next(iter(links), None)
    if selected is None:
        return None
    return selected.attrib.get("href") or _element_text(selected)


def _atom_publication(
    entry: ElementTree.Element,
    *,
    feed_url: str,
    collected_at: datetime,
) -> WebPublicationSnapshot | None:
    title = _element_text(_child(entry, "title"))
    if not title:
        return None
    url = _safe_article_url(_atom_link(entry), feed_url)
    published_value = _element_text(_child(entry, "published")) or _element_text(
        _child(entry, "updated")
    )
    published_at = _parse_datetime(published_value)
    date_is_inferred = published_at is None
    summary = _element_text(_child(entry, "summary"))
    content = _element_text(_child(entry, "content")) or summary
    categories = list(
        dict.fromkeys(
            value
            for child in _children(entry, "category")
            if (value := child.attrib.get("term") or _element_text(child))
        )
    )
    author_element = _child(entry, "author")
    author = _element_text(_child(author_element, "name")) if author_element is not None else None
    atom_id = _element_text(_child(entry, "id"))
    return WebPublicationSnapshot(
        external_id=_external_id(
            atom_id,
            url=url if _atom_link(entry) else "",
            title=title,
            published_value=published_value,
        ),
        title=title,
        url=url,
        author=author,
        summary=summary,
        content=content,
        categories=categories,
        published_at=published_at or collected_at,
        date_is_inferred=date_is_inferred,
        raw_xml=ElementTree.tostring(entry, encoding="unicode"),
    )


def parse_web_feed(
    payload: bytes,
    *,
    feed_url: str,
    source_kind: str,
    collected_at: datetime,
    max_entries: int,
) -> CollectedWebFeed:
    if b"<!DOCTYPE" in payload.upper() or b"<!ENTITY" in payload.upper():
        raise CollectorError("Web feed contains a prohibited XML declaration")
    try:
        root = ElementTree.fromstring(payload)
    except ElementTree.ParseError as exc:
        raise CollectorError(f"Web feed is not valid XML: {exc}") from exc

    root_name = _local_name(root.tag)
    if root_name in {"rss", "rdf"}:
        channel_element = _child(root, "channel")
        channel = channel_element if channel_element is not None else root
        raw_entries = _children(channel, "item") or _children(root, "item")
        platform = (
            _element_text(_child(channel, "title")) or urlparse(feed_url).hostname or feed_url
        )
        site_url = _safe_article_url(_element_text(_child(channel, "link")), feed_url)
        feed_format = "rss"
        parser = _rss_publication
    elif root_name == "feed":
        raw_entries = _children(root, "entry")
        platform = _element_text(_child(root, "title")) or urlparse(feed_url).hostname or feed_url
        site_url = _safe_article_url(_atom_link(root), feed_url)
        feed_format = "atom"
        parser = _atom_publication
    else:
        raise CollectorError("Web feed must be RSS, RDF/RSS, or Atom")

    publications: list[WebPublicationSnapshot] = []
    seen: set[str] = set()
    for entry in raw_entries:
        publication = parser(entry, feed_url=feed_url, collected_at=collected_at)
        if publication is None or publication.external_id in seen:
            continue
        publications.append(publication)
        seen.add(publication.external_id)
        if len(publications) >= max_entries:
            break
    return CollectedWebFeed(
        source_kind=source_kind,
        feed_url=feed_url,
        platform=platform[:100],
        site_url=site_url,
        feed_format=feed_format,
        publications=publications,
        collected_at=collected_at,
        truncated=len(publications) >= max_entries and len(raw_entries) > len(publications),
    )


def _validate_feed_url(feed_url: str) -> tuple[str, int]:
    parsed = urlparse(feed_url)
    if parsed.scheme not in {"http", "https"} or not parsed.hostname:
        raise ValueError("feed_url must be an absolute HTTP or HTTPS URL")
    if parsed.username or parsed.password:
        raise ValueError("feed_url must not contain credentials")
    hostname = parsed.hostname.casefold().rstrip(".")
    if hostname == "localhost" or hostname.endswith((".localhost", ".local", ".internal")):
        raise ValueError("feed_url must point to a public host")
    try:
        port = parsed.port or (443 if parsed.scheme == "https" else 80)
    except ValueError as exc:
        raise ValueError("feed_url contains an invalid port") from exc
    if port not in {80, 443}:
        raise ValueError("feed_url must use port 80 or 443")
    try:
        address = ipaddress.ip_address(hostname)
    except ValueError:
        pass
    else:
        if not address.is_global:
            raise ValueError("feed_url must point to a public host")
    return hostname, port


async def _ensure_public_dns(hostname: str, port: int) -> None:
    try:
        results = await asyncio.to_thread(
            socket.getaddrinfo,
            hostname,
            port,
            type=socket.SOCK_STREAM,
        )
    except OSError as exc:
        raise CollectorError(f"Web feed host could not be resolved: {hostname}") from exc
    addresses = {item[4][0] for item in results}
    if not addresses or any(not ipaddress.ip_address(value).is_global for value in addresses):
        raise CollectorError("Web feed host resolves to a non-public address")


async def _download(
    client: httpx.AsyncClient,
    feed_url: str,
    *,
    max_response_bytes: int,
    verify_dns: bool,
) -> tuple[bytes, str]:
    current_url = feed_url
    for _ in range(6):
        hostname, port = _validate_feed_url(current_url)
        if verify_dns:
            await _ensure_public_dns(hostname, port)
        try:
            async with client.stream("GET", current_url) as response:
                if response.status_code in REDIRECT_STATUSES:
                    location = response.headers.get("location")
                    if not location:
                        raise CollectorError("Web feed redirect is missing Location")
                    current_url = urljoin(current_url, location)
                    continue
                response.raise_for_status()
                chunks: list[bytes] = []
                size = 0
                async for chunk in response.aiter_bytes():
                    size += len(chunk)
                    if size > max_response_bytes:
                        raise CollectorError("Web feed exceeds the response size limit")
                    chunks.append(chunk)
                return b"".join(chunks), current_url
        except CollectorError:
            raise
        except httpx.HTTPError as exc:
            raise CollectorError(f"Web feed request failed: {exc}") from exc
    raise CollectorError("Web feed exceeded the redirect limit")


async def collect_web_feed(
    feed_url: str,
    *,
    source_kind: str,
    max_entries: int = 200,
    timeout_seconds: float = 20,
    max_response_bytes: int = 2_000_000,
    client: httpx.AsyncClient | None = None,
) -> CollectedWebFeed:
    if source_kind not in ALLOWED_SOURCE_KINDS:
        raise ValueError("source_kind must be engineering_blog or official_website")
    if not 1 <= max_entries <= 1000:
        raise ValueError("max_entries must be between 1 and 1000")
    if not 1024 <= max_response_bytes <= 10_000_000:
        raise ValueError("max_response_bytes must be between 1024 and 10000000")
    normalized_url = feed_url.strip()
    _validate_feed_url(normalized_url)
    collected_at = datetime.now(UTC)

    async def collect(active_client: httpx.AsyncClient, *, verify_dns: bool) -> CollectedWebFeed:
        payload, final_url = await _download(
            active_client,
            normalized_url,
            max_response_bytes=max_response_bytes,
            verify_dns=verify_dns,
        )
        return parse_web_feed(
            payload,
            feed_url=final_url,
            source_kind=source_kind,
            collected_at=collected_at,
            max_entries=max_entries,
        )

    if client is not None:
        return await collect(client, verify_dns=False)
    headers = {
        "Accept": "application/atom+xml, application/rss+xml, application/xml, text/xml",
        "User-Agent": "SerebraBot/0.1 (+evidence-first market intelligence)",
    }
    async with httpx.AsyncClient(
        timeout=timeout_seconds,
        follow_redirects=False,
        headers=headers,
    ) as active_client:
        return await collect(active_client, verify_dns=True)

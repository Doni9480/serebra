import asyncio
import json
import re
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from html.parser import HTMLParser
from typing import Any

import httpx

from backend.collectors.greenhouse import CollectorError
from backend.schemas.vacancy import SourceInput, VacancyInput

DEVKG_CHANNEL = "findwork"
DEVKG_PREVIEW_URL = f"https://t.me/s/{DEVKG_CHANNEL}"
DEVKG_ROOT = "https://devkg.com"
DEVKG_JOB_PATTERN = re.compile(r"https?://(?:www\.)?devkg\.com/(?:tg/)?(j-\d+)", re.I)
VOID_ELEMENTS = {"area", "base", "br", "col", "embed", "hr", "img", "input", "link", "meta"}


@dataclass(frozen=True)
class TelegramMessage:
    channel: str
    message_id: int
    text: str
    published_at: datetime

    @property
    def url(self) -> str:
        return f"https://t.me/{self.channel}/{self.message_id}"


@dataclass(frozen=True)
class DevKGVacancy:
    company_name: str
    vacancy: VacancyInput


@dataclass(frozen=True)
class CollectedDevKGVacancies:
    source: SourceInput
    vacancies: list[DevKGVacancy]
    collected_at: datetime
    messages_scanned: int
    details_loaded: int = 0
    details_failed: int = 0
    next_before_message_id: int | None = None
    reached_history_end: bool = False


@dataclass(frozen=True)
class DevKGDetails:
    company_name: str | None
    title: str | None
    description: str
    location: str | None
    country: str | None
    salary_from: Decimal | None
    salary_to: Decimal | None
    currency: str | None
    employment_type: str | None
    published_at: datetime | None


class _TelegramPreviewParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.stack: list[str] = []
        self.messages: list[TelegramMessage] = []
        self.current_post: str | None = None
        self.current_root_depth: int | None = None
        self.text_depth: int | None = None
        self.text_parts: list[str] = []
        self.published_at: datetime | None = None

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        classes = set((attributes.get("class") or "").split())
        is_void = tag in VOID_ELEMENTS
        if not is_void:
            self.stack.append(tag)

        post = attributes.get("data-post")
        if self.current_post is None and tag == "div" and post:
            self.current_post = post
            self.current_root_depth = len(self.stack)
            self.text_parts = []
            self.published_at = None

        if self.current_post is None:
            return
        if tag == "div" and "tgme_widget_message_text" in classes:
            self.text_depth = len(self.stack)
        elif tag == "time" and attributes.get("datetime"):
            self.published_at = _parse_datetime(attributes["datetime"] or "")
        elif tag == "br" and self.text_depth is not None:
            self.text_parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        depth = len(self.stack)
        if self.text_depth == depth and tag == "div":
            self.text_depth = None
        if self.current_post is not None and self.current_root_depth == depth and tag == "div":
            self._finish_message()
        if self.stack and self.stack[-1] == tag:
            self.stack.pop()

    def handle_data(self, data: str) -> None:
        if self.text_depth is not None:
            self.text_parts.append(data)

    def _finish_message(self) -> None:
        post = self.current_post or ""
        channel, separator, raw_message_id = post.partition("/")
        text = _clean_message_text("".join(self.text_parts))
        if separator and raw_message_id.isdigit() and text and self.published_at is not None:
            self.messages.append(
                TelegramMessage(
                    channel=channel,
                    message_id=int(raw_message_id),
                    text=text,
                    published_at=self.published_at,
                )
            )
        self.current_post = None
        self.current_root_depth = None
        self.text_depth = None
        self.text_parts = []
        self.published_at = None


class _StructuredDataParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.collecting = False
        self.parts: list[str] = []
        self.items: list[dict[str, Any]] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        attributes = dict(attrs)
        if tag == "script" and attributes.get("type", "").casefold() == "application/ld+json":
            self.collecting = True
            self.parts = []

    def handle_data(self, data: str) -> None:
        if self.collecting:
            self.parts.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag != "script" or not self.collecting:
            return
        self.collecting = False
        try:
            value = json.loads("".join(self.parts))
        except (json.JSONDecodeError, TypeError):
            return
        if isinstance(value, dict):
            self.items.append(value)


class _PlainTextParser(HTMLParser):
    block_tags = {"br", "div", "li", "ol", "p", "section", "ul"}

    def __init__(self) -> None:
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag in self.block_tags:
            self.parts.append("\n")

    def handle_endtag(self, tag: str) -> None:
        if tag in self.block_tags:
            self.parts.append("\n")

    def handle_data(self, data: str) -> None:
        self.parts.append(data)

    def text(self) -> str:
        return _clean_message_text("".join(self.parts))


def _parse_datetime(value: str) -> datetime | None:
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def _clean_message_text(value: str) -> str:
    lines = [" ".join(line.split()) for line in value.splitlines()]
    return "\n".join(line for line in lines if line).strip()


def parse_telegram_preview(html: str) -> list[TelegramMessage]:
    parser = _TelegramPreviewParser()
    parser.feed(html)
    return parser.messages


def devkg_details_url(external_id: str) -> str:
    return f"{DEVKG_ROOT}/tg/{external_id}"


def _plain_text(value: str) -> str:
    parser = _PlainTextParser()
    parser.feed(value)
    return parser.text()


def _json_ld_salary(value: Any) -> tuple[Decimal | None, Decimal | None, str | None]:
    if not isinstance(value, dict):
        return None, None, None
    currency = value.get("currency")
    amount = value.get("value")
    if isinstance(amount, dict):
        minimum = amount.get("minValue")
        maximum = amount.get("maxValue")
        fixed = amount.get("value")
    else:
        minimum = maximum = None
        fixed = amount

    def decimal(raw: Any) -> Decimal | None:
        try:
            return Decimal(str(raw)) if raw is not None else None
        except (ValueError, TypeError):
            return None

    salary_from = decimal(minimum if minimum is not None else fixed)
    salary_to = decimal(maximum if maximum is not None else fixed)
    return salary_from, salary_to, str(currency).upper() if currency else None


def _json_ld_location(value: Any) -> tuple[str | None, str | None]:
    if isinstance(value, list):
        value = value[0] if value else None
    if not isinstance(value, dict):
        return None, None
    address = value.get("address")
    if isinstance(address, str):
        location = address.strip() or None
        country = "Kyrgyzstan" if location and "bishkek" in location.casefold() else None
        return location, country
    if not isinstance(address, dict):
        return None, None
    location = address.get("addressLocality") or address.get("addressRegion")
    country_value = address.get("addressCountry")
    if isinstance(country_value, dict):
        country_value = country_value.get("name")
    return (
        str(location).strip() if location else None,
        str(country_value).strip() if country_value else None,
    )


def parse_devkg_details(html: str) -> DevKGDetails | None:
    parser = _StructuredDataParser()
    parser.feed(html)
    job = next(
        (item for item in parser.items if str(item.get("@type", "")).casefold() == "jobposting"),
        None,
    )
    if job is None:
        return None

    organization = job.get("hiringOrganization")
    company_name = organization.get("name") if isinstance(organization, dict) else None
    salary_from, salary_to, currency = _json_ld_salary(job.get("baseSalary"))
    location, country = _json_ld_location(job.get("jobLocation"))
    employment_type = job.get("employmentType")
    if isinstance(employment_type, list):
        employment_type = employment_type[0] if employment_type else None
    employment_types = {
        "FULL_TIME": "Full-time",
        "PART_TIME": "Part-time",
        "CONTRACT": "Contract",
        "TEMPORARY": "Temporary",
        "INTERN": "Internship",
    }
    published_at = _parse_datetime(str(job.get("datePosted", "")))
    description = _plain_text(str(job.get("description", "")))
    return DevKGDetails(
        company_name=str(company_name).strip() if company_name else None,
        title=str(job["title"]).strip() if job.get("title") else None,
        description=description,
        location=location,
        country=country,
        salary_from=salary_from,
        salary_to=salary_to,
        currency=currency,
        employment_type=employment_types.get(str(employment_type).upper())
        if employment_type
        else None,
        published_at=published_at,
    )


def _salary(text: str) -> tuple[Decimal | None, Decimal | None, str | None]:
    normalized = text.replace("\xa0", " ")
    match = re.search(
        r"(?:(От|До)\s+)?(\d[\d\s.,]*)"
        r"(?:\s*[-–—]\s*(\d[\d\s.,]*))?\s*(KGS|USD|EUR|RUB|KZT)\b",
        normalized,
        re.IGNORECASE,
    )
    if not match:
        return None, None, None

    prefix, first_raw, second_raw, currency = match.groups()

    def amount(value: str) -> Decimal:
        return Decimal(value.replace(" ", "").replace(",", "."))

    first = amount(first_raw)
    second = amount(second_raw) if second_raw else None
    if prefix and prefix.casefold() == "от":
        return first, second, currency.upper()
    if prefix and prefix.casefold() == "до":
        return None, first, currency.upper()
    if second is not None:
        return first, second, currency.upper()
    return first, first, currency.upper()


def _remote_type(text: str) -> str | None:
    lowered = text.casefold()
    if "гибрид" in lowered:
        return "Hybrid"
    if "удален" in lowered or "удалён" in lowered or "remote" in lowered:
        return "Remote"
    if "работа в офисе" in lowered or "#office" in lowered:
        return "Office"
    return None


def _location(text: str, remote_type: str | None) -> tuple[str | None, str | None]:
    tags = {tag.casefold() for tag in re.findall(r"#([\w-]+)", text)}
    locations = {
        "bishkek": ("Bishkek", "Kyrgyzstan"),
        "бишкек": ("Bishkek", "Kyrgyzstan"),
        "osh": ("Osh", "Kyrgyzstan"),
        "ош": ("Osh", "Kyrgyzstan"),
    }
    for tag, location in locations.items():
        if tag in tags:
            return location
    if remote_type == "Remote":
        return "Remote", None
    return None, None


def parse_devkg_vacancy(message: TelegramMessage) -> DevKGVacancy | None:
    job_match = DEVKG_JOB_PATTERN.search(message.text)
    first_line = message.text.partition("\n")[0]
    heading = re.match(r"^(?P<company>.+?):\s*(?P<title>.+)$", first_line)
    if job_match is None or heading is None:
        return None

    company = " ".join(heading.group("company").split()).strip()
    title = " ".join(heading.group("title").split()).strip()
    if not company or not title:
        return None
    salary_from, salary_to, currency = _salary(message.text)
    remote_type = _remote_type(message.text)
    location, country = _location(message.text, remote_type)
    return DevKGVacancy(
        company_name=company,
        vacancy=VacancyInput(
            external_id=job_match.group(1).lower(),
            title=title,
            description=message.text,
            url=message.url,
            details_url=devkg_details_url(job_match.group(1).lower()),
            location=location,
            country=country,
            salary_from=salary_from,
            salary_to=salary_to,
            currency=currency,
            remote_type=remote_type,
            published_at=message.published_at,
        ),
    )


async def collect_devkg(
    *,
    pages: int = 1,
    limit: int = 100,
    timeout_seconds: float = 20,
    include_details: bool = True,
    detail_concurrency: int = 5,
    before_message_id: int | None = None,
    client: httpx.AsyncClient | None = None,
) -> CollectedDevKGVacancies:
    if not 1 <= pages <= 20:
        raise ValueError("pages must be between 1 and 20")
    if not 1 <= limit <= 1000:
        raise ValueError("limit must be between 1 and 1000")
    if not 1 <= detail_concurrency <= 20:
        raise ValueError("detail_concurrency must be between 1 and 20")
    if before_message_id is not None and before_message_id < 1:
        raise ValueError("before_message_id must be positive")

    async def collect(
        active_client: httpx.AsyncClient,
    ) -> tuple[list[DevKGVacancy], int, int | None, bool]:
        unique: dict[str, DevKGVacancy] = {}
        scanned = 0
        before = before_message_id
        next_before = before_message_id
        reached_history_end = False
        for page in range(pages):
            params: dict[str, Any] = {"before": before} if before is not None else {}
            try:
                response = await active_client.get(DEVKG_PREVIEW_URL, params=params)
                response.raise_for_status()
            except httpx.HTTPError as exc:
                raise CollectorError(f"Telegram DevKG request failed: {exc}") from exc
            messages = parse_telegram_preview(response.text)
            if not messages:
                if page == 0 and before_message_id is None:
                    raise CollectorError("Telegram DevKG returned no public messages")
                reached_history_end = True
                break
            ordered_messages = sorted(messages, key=lambda item: item.message_id, reverse=True)
            for message in ordered_messages:
                scanned += 1
                vacancy = parse_devkg_vacancy(message)
                if vacancy is not None:
                    external_id = vacancy.vacancy.external_id or message.url
                    existing = unique.get(external_id)
                    if (
                        existing is None
                        or vacancy.vacancy.published_at > existing.vacancy.published_at
                    ):
                        unique[external_id] = vacancy
                    if len(unique) >= limit:
                        return (
                            sorted(
                                unique.values(),
                                key=lambda item: item.vacancy.published_at,
                                reverse=True,
                            ),
                            scanned,
                            message.message_id,
                            False,
                        )
            oldest_id = min(message.message_id for message in messages)
            if before is not None and oldest_id >= before:
                reached_history_end = True
                break
            before = oldest_id
            next_before = oldest_id
        return (
            sorted(unique.values(), key=lambda item: item.vacancy.published_at, reverse=True),
            scanned,
            next_before,
            reached_history_end,
        )

    async def enrich(
        active_client: httpx.AsyncClient, vacancies: list[DevKGVacancy]
    ) -> tuple[list[DevKGVacancy], int, int]:
        if not include_details:
            return vacancies, 0, 0
        semaphore = asyncio.Semaphore(detail_concurrency)

        async def enrich_one(item: DevKGVacancy) -> tuple[DevKGVacancy, bool]:
            details_url = item.vacancy.details_url
            if not details_url:
                return item, False
            try:
                async with semaphore:
                    response = await active_client.get(details_url)
                    response.raise_for_status()
            except httpx.HTTPError:
                return item, False
            details = parse_devkg_details(response.text)
            if details is None:
                return item, False
            vacancy = item.vacancy
            enriched = vacancy.model_copy(
                update={
                    "title": details.title or vacancy.title,
                    "description": details.description or vacancy.description,
                    "location": details.location or vacancy.location,
                    "country": details.country or vacancy.country,
                    "salary_from": details.salary_from
                    if details.salary_from is not None
                    else vacancy.salary_from,
                    "salary_to": details.salary_to
                    if details.salary_to is not None
                    else vacancy.salary_to,
                    "currency": details.currency or vacancy.currency,
                    "employment_type": details.employment_type or vacancy.employment_type,
                    "published_at": details.published_at or vacancy.published_at,
                }
            )
            return DevKGVacancy(
                company_name=details.company_name or item.company_name,
                vacancy=enriched,
            ), True

        results = await asyncio.gather(*(enrich_one(item) for item in vacancies))
        loaded = sum(1 for _, success in results if success)
        return [item for item, _ in results], loaded, len(results) - loaded

    headers = {"User-Agent": "Mozilla/5.0 (compatible; SerebraBot/0.1; +https://devkg.com)"}
    if client is None:
        async with httpx.AsyncClient(
            timeout=timeout_seconds,
            follow_redirects=True,
            headers=headers,
        ) as owned_client:
            vacancies, messages_scanned, next_before, reached_history_end = await collect(
                owned_client
            )
            vacancies, details_loaded, details_failed = await enrich(owned_client, vacancies)
    else:
        vacancies, messages_scanned, next_before, reached_history_end = await collect(client)
        vacancies, details_loaded, details_failed = await enrich(client, vacancies)

    return CollectedDevKGVacancies(
        source=SourceInput(platform="Telegram / DevKG", url=DEVKG_PREVIEW_URL),
        vacancies=vacancies,
        collected_at=datetime.now(UTC),
        messages_scanned=messages_scanned,
        details_loaded=details_loaded,
        details_failed=details_failed,
        next_before_message_id=next_before,
        reached_history_end=reached_history_end,
    )

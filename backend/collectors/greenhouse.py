from dataclasses import dataclass
from datetime import UTC, datetime
from html import unescape
from html.parser import HTMLParser
from typing import Any

import httpx

from backend.schemas.vacancy import SourceInput, VacancyInput

GREENHOUSE_API_ROOT = "https://boards-api.greenhouse.io/v1/boards"


class CollectorError(RuntimeError):
    """A source could not provide a safe, complete vacancy snapshot."""


class _TextExtractor(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.parts: list[str] = []

    def handle_data(self, data: str) -> None:
        cleaned = " ".join(data.split())
        if cleaned:
            self.parts.append(cleaned)


@dataclass(frozen=True)
class CollectedVacancies:
    source: SourceInput
    vacancies: list[VacancyInput]
    collected_at: datetime


def _plain_text(value: str) -> str:
    decoded = unescape(unescape(value))
    parser = _TextExtractor()
    parser.feed(decoded)
    return "\n".join(parser.parts)


def _required_string(job: dict[str, Any], field: str) -> str:
    value = job.get(field)
    if value is None or not str(value).strip():
        raise CollectorError(f"Greenhouse job is missing required field: {field}")
    return str(value).strip()


def _department(job: dict[str, Any]) -> str | None:
    departments = job.get("departments")
    if not isinstance(departments, list):
        return None
    for department in departments:
        if isinstance(department, dict) and department.get("name"):
            return str(department["name"])
    return None


def _vacancy(job: dict[str, Any]) -> VacancyInput:
    location_data = job.get("location")
    location = None
    if isinstance(location_data, dict) and location_data.get("name"):
        location = str(location_data["name"])
    content = job.get("content")
    return VacancyInput(
        external_id=_required_string(job, "id"),
        title=_required_string(job, "title"),
        description=_plain_text(content) if isinstance(content, str) else "",
        url=_required_string(job, "absolute_url"),
        location=location,
        department=_department(job),
        published_at=_required_string(job, "updated_at"),
    )


def _parse_payload(
    payload: Any, *, board_token: str, max_jobs: int, collected_at: datetime
) -> CollectedVacancies:
    if not isinstance(payload, dict) or not isinstance(payload.get("jobs"), list):
        raise CollectorError("Greenhouse returned an invalid jobs payload")
    jobs = payload["jobs"]
    meta = payload.get("meta")
    total = meta.get("total") if isinstance(meta, dict) else None
    if not isinstance(total, int) or total != len(jobs):
        raise CollectorError("Greenhouse returned an incomplete jobs snapshot")
    if total > max_jobs:
        raise CollectorError(f"Greenhouse snapshot exceeds the {max_jobs} job safety limit")
    if any(not isinstance(job, dict) for job in jobs):
        raise CollectorError("Greenhouse returned an invalid job record")

    source_url = f"{GREENHOUSE_API_ROOT}/{board_token}/jobs"
    return CollectedVacancies(
        source=SourceInput(platform="Greenhouse", url=source_url),
        vacancies=[_vacancy(job) for job in jobs],
        collected_at=collected_at,
    )


async def collect_greenhouse(
    board_token: str,
    *,
    timeout_seconds: float = 20,
    max_jobs: int = 5000,
    client: httpx.AsyncClient | None = None,
) -> CollectedVacancies:
    url = f"{GREENHOUSE_API_ROOT}/{board_token}/jobs"

    async def fetch(active_client: httpx.AsyncClient) -> httpx.Response:
        try:
            response = await active_client.get(url, params={"content": "true"})
            response.raise_for_status()
            return response
        except httpx.HTTPError as exc:
            raise CollectorError(f"Greenhouse request failed: {exc}") from exc

    if client is None:
        async with httpx.AsyncClient(
            timeout=timeout_seconds, follow_redirects=True
        ) as owned_client:
            response = await fetch(owned_client)
    else:
        response = await fetch(client)

    try:
        payload = response.json()
    except ValueError as exc:
        raise CollectorError("Greenhouse returned invalid JSON") from exc
    return _parse_payload(
        payload,
        board_token=board_token,
        max_jobs=max_jobs,
        collected_at=datetime.now(UTC),
    )

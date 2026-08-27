import re
import unicodedata


def normalize_company_name(value: str) -> str:
    """Return a stable display name without changing the company's branding."""
    normalized = unicodedata.normalize("NFKC", value)
    normalized = normalized.replace("«", '"').replace("»", '"')
    normalized = normalized.replace("“", '"').replace("”", '"').replace("„", '"')
    return " ".join(normalized.split()).strip(" ,")


def company_identity_key(value: str) -> str:
    """Build a conservative comparison key for names coming from public feeds."""
    normalized = normalize_company_name(value).casefold()
    return re.sub(r"[^\w]+", "", normalized, flags=re.UNICODE)

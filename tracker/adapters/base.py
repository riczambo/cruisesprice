"""Base adapter and shared HTTP/parsing utilities."""

from __future__ import annotations

from abc import ABC, abstractmethod
from datetime import datetime, timezone
import re
from zoneinfo import ZoneInfo

import requests
from requests.adapters import HTTPAdapter
from urllib3.util.retry import Retry

from ..models import CruiseConfig, PriceSnapshot

ROME_TZ = ZoneInfo("Europe/Rome")

DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/131.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "it-IT,it;q=0.9,en-US;q=0.8,en;q=0.7",
}


def build_http_session() -> requests.Session:
    """Create a requests Session with conservative retries for transient errors."""
    session = requests.Session()
    retry = Retry(
        total=3,
        backoff_factor=1.0,
        status_forcelist=[429, 500, 502, 503, 504],
        allowed_methods=["GET", "HEAD"],
    )
    adapter = HTTPAdapter(max_retries=retry)
    session.mount("https://", adapter)
    session.mount("http://", adapter)
    session.headers.update(DEFAULT_HEADERS)
    return session


def current_rome_date_and_iso() -> tuple[str, str]:
    """Return (YYYY-MM-DD in Europe/Rome, UTC ISO-8601 timestamp)."""
    now_utc = datetime.now(timezone.utc)
    now_rome = now_utc.astimezone(ROME_TZ)
    return now_rome.strftime("%Y-%m-%d"), now_utc.strftime("%Y-%m-%dT%H:%M:%SZ")


def parse_eur_price(raw_value: str | int | float | None) -> float | None:
    """Parse an Italian or international EUR price string into a float."""
    if raw_value is None:
        return None
    if isinstance(raw_value, (int, float)):
        return float(raw_value) if raw_value > 0 else None

    text = str(raw_value).strip()
    if not text:
        return None

    # Keep digits, dots, commas
    match = re.search(r"(\d[\d\.\,\s]*\d|\d+)", text)
    if not match:
        return None

    cleaned = re.sub(r"\s+", "", match.group(1))
    # Handle Italian format: 1.249,50 -> 1249.50 or 1.249 -> 1249
    if "," in cleaned and "." in cleaned:
        if cleaned.rfind(",") > cleaned.rfind("."):
            cleaned = cleaned.replace(".", "").replace(",", ".")
        else:
            cleaned = cleaned.replace(",", "")
    elif "," in cleaned:
        parts = cleaned.split(",")
        if len(parts[-1]) == 2:
            cleaned = cleaned.replace(",", ".")
        else:
            cleaned = cleaned.replace(",", "")
    elif "." in cleaned:
        parts = cleaned.split(".")
        if len(parts[-1]) == 3 and len(parts) >= 2:
            cleaned = cleaned.replace(".", "")

    try:
        val = float(cleaned)
        return round(val, 2) if val > 0 else None
    except ValueError:
        return None


class BaseAdapter(ABC):
    """Abstract base class for cruise price scrapers."""

    name: str = "base"

    def __init__(self, session: requests.Session | None = None, timeout: int = 20) -> None:
        self.session = session or build_http_session()
        self.timeout = timeout

    @abstractmethod
    def fetch_snapshot(self, cruise: CruiseConfig) -> PriceSnapshot:
        """Fetch current price snapshot for the given cruise."""

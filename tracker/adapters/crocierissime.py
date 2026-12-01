"""Crocierissime.it adapter supporting MSC Crociere, Costa Crociere, and all listed lines."""

from __future__ import annotations

import json
import re
from typing import Any
from urllib.parse import urlparse

from bs4 import BeautifulSoup

from ..models import CabinPrices, CruiseConfig, PriceSnapshot
from .base import BaseAdapter, current_rome_date_and_iso, parse_eur_price

DEFAULT_SITE_ID = "8da0a1c9-b7f8-4121-8260-5fb699ed1414"
DEFAULT_BACKEND_PREFIX = "/public-sites"

CABIN_TYPE_MAP = {
    1: "interior",
    2: "exterior",
    3: "balcony",
    4: "suite",
}

CABIN_NAME_MAP = {
    "INTERIOR": "interior",
    "EXTERIOR": "exterior",
    "BALCONY": "balcony",
    "SUITE": "suite",
}


class CrocierissimeAdapter(BaseAdapter):
    """Fetch structured cruise & per-cabin prices from Crocierissime.it."""

    name = "crocierissime"

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._site_config: tuple[str, str] | None = None
        self._html_cache: dict[str, tuple[dict[str, Any], str | None]] = {}
        self._departures_cache: dict[str, list[dict[str, Any]]] = {}

    def _get_site_config(self) -> tuple[str, str]:
        """Return (backend_prefix, site_id) from /config/config.js with fallback."""
        if self._site_config is not None:
            return self._site_config

        backend_prefix = DEFAULT_BACKEND_PREFIX
        site_id = DEFAULT_SITE_ID
        try:
            resp = self.session.get(
                "https://www.crocierissime.it/config/config.js",
                timeout=self.timeout,
            )
            if resp.ok:
                m_url = re.search(
                    r'PUBLIC_SITES_BACKEND_URL:\s*"([^"]+)"', resp.text
                )
                m_id = re.search(r'SELF_IDENTIFIER:\s*"([^"]+)"', resp.text)
                if m_url:
                    backend_prefix = m_url.group(1).rstrip("/")
                if m_id:
                    site_id = m_id.group(1)
        except Exception:
            pass

        self._site_config = (backend_prefix, site_id)
        return self._site_config

    @staticmethod
    def extract_cruise_id(url: str, html: str = "") -> str | None:
        """Extract numeric cruise ID from URL suffix or embedded HTML."""
        parsed = urlparse(url)
        m = re.search(r"-(\d+)(?:/)?$", parsed.path)
        if m:
            return m.group(1)
        if html:
            m_html = re.search(r'"idCruise"\s*:\s*(\d+)', html.replace('\\"', '"'))
            if m_html:
                return m_html.group(1)
        return None

    @staticmethod
    def parse_html_metadata(html: str) -> dict[str, Any]:
        """Extract ship, company, departure port, duration, and JSON-LD fallback price."""
        soup = BeautifulSoup(html, "html.parser")
        meta: dict[str, Any] = {
            "company": None,
            "ship": None,
            "departure_port": None,
            "duration_nights": None,
            "fallback_price": None,
            "fallback_departure_date": None,
            "available": True,
        }

        title_text = soup.title.get_text(" ", strip=True) if soup.title else ""
        # Example: "Crociera Adriatico da Venezia, le 2027-05-16 di 889 € a bordo della MSC Armonia"
        m_port = re.search(r"\bda\s+(.+?),\s+le\s+(\d{4}-\d{2}-\d{2})\b", title_text)
        if m_port:
            meta["departure_port"] = m_port.group(1).strip()
            meta["fallback_departure_date"] = m_port.group(2).strip()

        m_ship = re.search(r"\ba bordo della\s+(.+?)$", title_text)
        if m_ship:
            meta["ship"] = m_ship.group(1).strip()

        for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
            raw = script.string or script.get_text()
            if not raw:
                continue
            try:
                data = json.loads(raw)
            except json.JSONDecodeError:
                continue
            graph = data.get("@graph", [data]) if isinstance(data, dict) else []
            for item in graph:
                if not isinstance(item, dict) or item.get("@type") != "Product":
                    continue
                brand = item.get("brand")
                if isinstance(brand, dict) and brand.get("name"):
                    meta["company"] = str(brand["name"]).strip()
                desc = str(item.get("description") or "")
                m_dur = re.search(r"\bdi\s+(\d+)\s+notti\b", desc)
                if m_dur:
                    meta["duration_nights"] = int(m_dur.group(1))
                offers = item.get("offers")
                if isinstance(offers, dict):
                    meta["fallback_price"] = parse_eur_price(offers.get("price"))
                    avail = str(offers.get("availability") or "")
                    if "OutOfStock" in avail:
                        meta["available"] = False
                    if not meta["fallback_departure_date"] and offers.get("priceValidUntil"):
                        meta["fallback_departure_date"] = str(
                            offers["priceValidUntil"]
                        ).strip()

        if meta["duration_nights"] is None:
            m_dur_html = re.search(r'"duration"\s*:\s*(\d+)', html.replace('\\"', '"'))
            if m_dur_html:
                meta["duration_nights"] = int(m_dur_html.group(1))

        return meta

    @staticmethod
    def select_departure(
        departures: list[dict[str, Any]],
        target_date: str | None,
    ) -> dict[str, Any] | None:
        """Pick the requested departure date, or the cheapest available one."""
        if not departures:
            return None
        if target_date:
            for dep in departures:
                if str(dep.get("departureDate") or "").strip() == target_date:
                    return dep
            return None

        available_deps = [d for d in departures if not d.get("full", False)]
        pool = available_deps or departures

        def _price_key(dep: dict[str, Any]) -> float:
            bp = dep.get("bestPrice") or {}
            p = (bp.get("cruise") or {}).get("price")
            return float(p) if p is not None else float("inf")

        return min(pool, key=_price_key)

    @staticmethod
    def extract_cabin_prices(departure: dict[str, Any]) -> CabinPrices:
        """Extract best cruise-only EUR price per cabin category."""
        prices: dict[str, float | None] = {
            "interior": None,
            "exterior": None,
            "balcony": None,
            "suite": None,
        }
        for cabin in departure.get("cabins") or []:
            if not isinstance(cabin, dict) or cabin.get("full"):
                continue
            key = CABIN_TYPE_MAP.get(cabin.get("cabinType"))
            if not key:
                cname = str(cabin.get("cabinName") or "").upper()
                key = CABIN_NAME_MAP.get(cname)
            if not key:
                continue
            bp = cabin.get("bestPrice") or {}
            price = parse_eur_price((bp.get("cruise") or {}).get("price"))
            if price is not None:
                current = prices[key]
                if current is None or price < current:
                    prices[key] = price

        return CabinPrices(**prices)

    def fetch_snapshot(self, cruise: CruiseConfig) -> PriceSnapshot:
        """Fetch live cruise pricing snapshot from Crocierissime."""
        obs_date, timestamp = current_rome_date_and_iso()

        if cruise.url in self._html_cache:
            meta, cruise_id = self._html_cache[cruise.url]
        else:
            html_resp = self.session.get(cruise.url, timeout=self.timeout)
            html_resp.raise_for_status()
            meta = self.parse_html_metadata(html_resp.text)
            cruise_id = self.extract_cruise_id(cruise.url, html_resp.text)
            self._html_cache[cruise.url] = (meta, cruise_id)

        company = meta["company"] or cruise.company

        if not cruise_id:
            if meta["fallback_price"] is not None:
                return PriceSnapshot(
                    date=obs_date,
                    timestamp=timestamp,
                    cruise_id=cruise.id,
                    cruise_name=cruise.name,
                    company=company,
                    source_url=cruise.url,
                    status="ok",
                    ship=meta["ship"],
                    departure_date=cruise.departure_date or meta["fallback_departure_date"],
                    departure_port=meta["departure_port"],
                    duration_nights=meta["duration_nights"],
                    price_eur=meta["fallback_price"],
                    available=meta["available"],
                )
            return PriceSnapshot(
                date=obs_date,
                timestamp=timestamp,
                cruise_id=cruise.id,
                cruise_name=cruise.name,
                company=company,
                source_url=cruise.url,
                status="error",
                available=False,
                error="Impossibile individuare l'ID crociera nell'URL Crocierissime.",
            )

        backend_prefix, site_id = self._get_site_config()
        if cruise_id in self._departures_cache:
            departures = self._departures_cache[cruise_id]
        else:
            departures_url = (
                f"https://www.crocierissime.it{backend_prefix}"
                f"/product/site/{site_id}/cruise/{cruise_id}/departures"
            )
            dep_resp = self.session.get(
                departures_url,
                headers={"Accept": "application/json"},
                timeout=self.timeout,
            )
            dep_resp.raise_for_status()
            departures = dep_resp.json()
            if not isinstance(departures, list):
                departures = departures.get("departures", []) if isinstance(departures, dict) else []
            self._departures_cache[cruise_id] = departures

        selected = self.select_departure(departures, cruise.departure_date)
        if selected is None:
            if cruise.departure_date:
                return PriceSnapshot(
                    date=obs_date,
                    timestamp=timestamp,
                    cruise_id=cruise.id,
                    cruise_name=cruise.name,
                    company=company,
                    source_url=cruise.url,
                    status="not_found",
                    ship=meta["ship"],
                    departure_date=cruise.departure_date,
                    departure_port=meta["departure_port"],
                    duration_nights=meta["duration_nights"],
                    available=False,
                    error=(
                        f"Partenza {cruise.departure_date} non trovata tra le "
                        f"{len(departures)} date attive."
                    ),
                )
            # Fallback to HTML metadata if departures list is empty
            return PriceSnapshot(
                date=obs_date,
                timestamp=timestamp,
                cruise_id=cruise.id,
                cruise_name=cruise.name,
                company=company,
                source_url=cruise.url,
                status="ok" if meta["fallback_price"] else "not_found",
                ship=meta["ship"],
                departure_date=meta["fallback_departure_date"],
                departure_port=meta["departure_port"],
                duration_nights=meta["duration_nights"],
                price_eur=meta["fallback_price"],
                available=bool(meta["fallback_price"]),
                error=None if meta["fallback_price"] else "Nessuna partenza disponibile.",
            )

        cabin_prices = self.extract_cabin_prices(selected)
        best_price_obj = selected.get("bestPrice") or {}
        price_eur = parse_eur_price((best_price_obj.get("cruise") or {}).get("price"))
        package_price_eur = parse_eur_price(
            (best_price_obj.get("package") or {}).get("price")
        )
        detail = best_price_obj.get("detail") or {}
        cabin_cat = detail.get("cabinGroupCode") or detail.get("categoryName")
        fare_type = detail.get("fareType")
        filling_rate = selected.get("fillingRate")
        is_full = bool(selected.get("full", False))

        valid_cabin_vals = [
            v
            for v in (
                cabin_prices.interior,
                cabin_prices.exterior,
                cabin_prices.balcony,
                cabin_prices.suite,
            )
            if v is not None
        ]
        if price_eur is None and valid_cabin_vals:
            price_eur = min(valid_cabin_vals)

        status = "sold_out" if is_full and price_eur is None else "ok"
        return PriceSnapshot(
            date=obs_date,
            timestamp=timestamp,
            cruise_id=cruise.id,
            cruise_name=cruise.name,
            company=company,
            source_url=cruise.url,
            status=status,
            ship=meta["ship"],
            departure_date=str(selected.get("departureDate") or cruise.departure_date or ""),
            departure_port=meta["departure_port"],
            duration_nights=meta["duration_nights"],
            price_eur=price_eur,
            cabin_prices=cabin_prices,
            package_price_eur=package_price_eur,
            cabin_category=str(cabin_cat) if cabin_cat else None,
            fare_type=str(fare_type) if fare_type else None,
            filling_rate=int(filling_rate) if filling_rate is not None else None,
            available=not is_full,
        )

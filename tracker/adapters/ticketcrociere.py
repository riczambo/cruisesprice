"""Ticketcrociere.it adapter respecting robots.txt (ship-month & itinerary pages)."""

from __future__ import annotations

import json
import re
from typing import Any

from bs4 import BeautifulSoup

from ..models import CabinPrices, CruiseConfig, PriceSnapshot
from .base import BaseAdapter, current_rome_date_and_iso, parse_eur_price

ITALIAN_MONTHS = {
    "gen": "01",
    "feb": "02",
    "mar": "03",
    "apr": "04",
    "mag": "05",
    "giu": "06",
    "lug": "07",
    "ago": "08",
    "set": "09",
    "ott": "10",
    "nov": "11",
    "dic": "12",
}


def parse_italian_short_date(label: str) -> str | None:
    """Convert '15 lug 2027' -> '2027-07-15'."""
    m = re.search(r"(\d{1,2})\s+([a-zà]{3,4})\s+(\d{4})", label.strip().lower())
    if not m:
        return None
    day = int(m.group(1))
    mon = ITALIAN_MONTHS.get(m.group(2)[:3])
    year = int(m.group(3))
    if not mon:
        return None
    return f"{year:04d}-{mon}-{day:02d}"


class TicketcrociereAdapter(BaseAdapter):
    """Extract cruise starting prices from Ticketcrociere ship-month or itinerary pages."""

    name = "ticketcrociere"

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._page_cache: dict[str, dict[str, dict[str, Any]]] = {}
        self._itinerary_links_cache: dict[str, list[str]] = {}

    @staticmethod
    def parse_page_departures(html: str) -> tuple[dict[str, dict[str, Any]], list[str]]:
        """Parse departure date -> {price, url, available, description} and itinerary links."""
        by_date: dict[str, dict[str, Any]] = {}
        soup = BeautifulSoup(html, "html.parser")

        for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
            raw = script.string or script.get_text()
            if not raw or "ItemList" not in raw:
                continue
            try:
                payload = json.loads(raw)
            except json.JSONDecodeError:
                continue
            nodes = payload.get("@graph", [payload]) if isinstance(payload, dict) else []
            for node in nodes:
                if not isinstance(node, dict) or node.get("@type") != "ItemList":
                    continue
                for el in node.get("itemListElement") or []:
                    item = el.get("item") if isinstance(el, dict) else None
                    if not isinstance(item, dict):
                        continue
                    offers = item.get("offers") or {}
                    dep_date = str(offers.get("priceValidUntil") or "").strip()
                    price = parse_eur_price(offers.get("price"))
                    avail = "OutOfStock" not in str(offers.get("availability") or "")
                    if dep_date and price is not None:
                        existing = by_date.get(dep_date)
                        if existing is None or price < existing["price"]:
                            by_date[dep_date] = {
                                "price": price,
                                "url": str(item.get("url") or "").strip() or None,
                                "available": avail,
                                "description": str(item.get("description") or "").strip(),
                            }

        # Also parse departure selector buttons on 2-segment /croc/<ship>/<itin> pages
        for m in re.finditer(
            r"location\.href\s*=\s*['\"]([^'\"]+)['\"][^>]*>\s*<span>([^<]+)</span>\s*<strong>([^<]+)</strong>",
            html,
            re.S,
        ):
            dep_path, date_label, price_str = m.group(1), m.group(2), m.group(3)
            dep_date = parse_italian_short_date(date_label)
            price = parse_eur_price(price_str)
            if dep_date and price is not None:
                full_url = (
                    dep_path
                    if dep_path.startswith("http")
                    else f"https://www.ticketcrociere.it{dep_path}"
                )
                existing = by_date.get(dep_date)
                if existing is None or price < existing["price"]:
                    by_date[dep_date] = {
                        "price": price,
                        "url": full_url,
                        "available": True,
                        "description": "",
                    }

        itinerary_links = sorted(
            set(
                re.findall(
                    r'href=["\'](/it/co/[^"\']+/croc/\d+/[^/"\']+)["\']',
                    html,
                )
            )
        )
        return by_date, itinerary_links

    def _load_page(self, url: str) -> tuple[dict[str, dict[str, Any]], list[str]]:
        if url in self._page_cache:
            return self._page_cache[url], self._itinerary_links_cache.get(url, [])
        resp = self.session.get(url, timeout=self.timeout)
        resp.raise_for_status()
        by_date, itin_links = self.parse_page_departures(resp.text)
        self._page_cache[url] = by_date
        self._itinerary_links_cache[url] = itin_links
        return by_date, itin_links

    def fetch_snapshot(self, cruise: CruiseConfig) -> PriceSnapshot:
        """Fetch Ticketcrociere price for the exact cruise departure date."""
        obs_date, timestamp = current_rome_date_and_iso()
        by_date, itin_links = self._load_page(cruise.url)
        target_date = cruise.departure_date

        matched = by_date.get(target_date) if target_date else None

        # If target_date wasn't in the top 10 of a month page, scan its allowed 2-segment /croc/ itinerary pages
        if matched is None and target_date and "/na/" in cruise.url and itin_links:
            for rel_path in itin_links:
                itin_url = f"https://www.ticketcrociere.it{rel_path}"
                sub_dates, _ = self._load_page(itin_url)
                if target_date in sub_dates:
                    matched = sub_dates[target_date]
                    break

        if matched is None and not target_date and by_date:
            first_date = min(by_date, key=lambda d: by_date[d]["price"])
            target_date = first_date
            matched = by_date[first_date]

        if matched is None:
            return PriceSnapshot(
                date=obs_date,
                timestamp=timestamp,
                cruise_id=cruise.id,
                cruise_name=cruise.name,
                company=cruise.company,
                source_url=cruise.url,
                departure_date=target_date,
                status="not_found",
                available=False,
                error=(
                    f"Partenza {target_date or 'auto'} non trovata su Ticketcrociere."
                ),
            )

        price = matched["price"]
        return PriceSnapshot(
            date=obs_date,
            timestamp=timestamp,
            cruise_id=cruise.id,
            cruise_name=cruise.name,
            company=cruise.company,
            source_url=matched.get("url") or cruise.url,
            departure_date=target_date,
            status="ok",
            price_eur=price,
            cabin_prices=CabinPrices(interior=price),
            cabin_category="INTERIOR",
            available=bool(matched.get("available", True)),
        )

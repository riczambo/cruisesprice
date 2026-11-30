"""Official CostaCrociere.it adapter using Costa's public search API."""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import urlparse

from ..models import CabinPrices, CruiseConfig, PriceSnapshot
from .base import BaseAdapter, current_rome_date_and_iso, parse_eur_price

COSTA_SEARCH_URL = "https://www.costacrociere.it/search/costa_it_IT/cruisesearch"

COSTA_HEADERS = {
    "Accept": "application/json",
    "brand": "costa",
    "locale": "it_IT",
    "country": "IT",
}


class CostaCrociereAdapter(BaseAdapter):
    """Fetch official cruise prices directly from www.costacrociere.it."""

    name = "costacrociere"

    @staticmethod
    def parse_url_ids(url: str) -> tuple[str | None, str | None]:
        """Extract (itinerary_id, cruise_code) from /cruises/<ITINERARY>/<CODE>.html."""
        path = urlparse(url).path.strip("/")
        m = re.search(r"cruises/([A-Z0-9]+)/([A-Z0-9]+?)(?:_[A-Z0-9]+)?\.html$", path, re.I)
        if m:
            return m.group(1).upper(), m.group(2).upper()
        return None, None

    @staticmethod
    def infer_date_from_code(cruise_code: str | None) -> str | None:
        """Infer YYYY-MM-DD from Costa cruise code like SM07270715 -> 2027-07-15."""
        if not cruise_code:
            return None
        m = re.search(r"(\d{2})(\d{2})(\d{2})$", cruise_code)
        if not m:
            return None
        yy, mm, dd = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if 1 <= mm <= 12 and 1 <= dd <= 31:
            return f"20{yy:02d}-{mm:02d}-{dd:02d}"
        return None

    @staticmethod
    def parse_nights(item: dict[str, Any]) -> int | None:
        """Parse nights from dayAndNightName ('8 giorni (7 notti)') or duration."""
        label = str(item.get("dayAndNightName") or "")
        m = re.search(r"\((\d+)\s+nott", label, re.I)
        if m:
            return int(m.group(1))
        dur = item.get("duration")
        if dur is not None and str(dur).isdigit():
            return int(dur)
        return None

    @staticmethod
    def detect_fare_type(item: dict[str, Any], best_price: float | None) -> str | None:
        """Identify which Costa fare tier matches the lowest anonymous price."""
        if best_price is None:
            return None
        for code in ("PROMO", "MYCRUISE", "MYALLINC", "MYEXPLOR", "MYSHOREX"):
            val = parse_eur_price(item.get(f"price_EUR_anonymous_{code}"))
            if val is not None and abs(val - best_price) < 0.01:
                return code
        return None

    def _query_search(self, fq: str, rows: int = 50) -> list[dict[str, Any]]:
        resp = self.session.get(
            COSTA_SEARCH_URL,
            params={"fq": fq, "rows": rows},
            headers=COSTA_HEADERS,
            timeout=self.timeout,
        )
        resp.raise_for_status()
        data = resp.json()
        results = data.get("searchResults")
        return results if isinstance(results, list) else []

    def fetch_snapshot(self, cruise: CruiseConfig) -> PriceSnapshot:
        """Fetch official Costa Crociere price snapshot for the given URL."""
        obs_date, timestamp = current_rome_date_and_iso()
        itinerary_id, cruise_code = self.parse_url_ids(cruise.url)
        target_date = cruise.departure_date or self.infer_date_from_code(cruise_code)

        if not itinerary_id and not target_date:
            return PriceSnapshot(
                date=obs_date,
                timestamp=timestamp,
                cruise_id=cruise.id,
                cruise_name=cruise.name,
                company="Costa Crociere",
                source_url=cruise.url,
                status="error",
                available=False,
                error=(
                    "URL Costa Crociere non riconosciuto: usa il link della singola "
                    "crociera (es. https://www.costacrociere.it/cruises/CIV07AD6/SM07270715.html)."
                ),
            )

        candidates: list[dict[str, Any]] = []
        if itinerary_id and target_date:
            fq = (
                f"itineraryId:{itinerary_id} AND "
                f"departDate:[{target_date}T00:00:00Z TO {target_date}T23:59:59Z]"
            )
            candidates = self._query_search(fq, rows=20)

        if not candidates and itinerary_id:
            candidates = self._query_search(f"itineraryId:{itinerary_id}", rows=50)

        if not candidates and cruise_code and len(cruise_code) >= 2 and target_date:
            ship_code = cruise_code[:2]
            fq = (
                f"shipId:{ship_code} AND "
                f"departDate:[{target_date}T00:00:00Z TO {target_date}T23:59:59Z]"
            )
            candidates = self._query_search(fq, rows=30)

        selected: dict[str, Any] | None = None
        if cruise_code:
            selected = next(
                (
                    c
                    for c in candidates
                    if str(c.get("cruiseId") or "").upper().startswith(cruise_code)
                ),
                None,
            )
        if selected is None and target_date:
            selected = next(
                (
                    c
                    for c in candidates
                    if str(c.get("departureDate") or "")[:10] == target_date
                ),
                None,
            )
        if selected is None and not target_date and candidates:
            selected = min(
                candidates,
                key=lambda c: parse_eur_price(c.get("price_EUR_anonymous")) or float("inf"),
            )

        if selected is None:
            return PriceSnapshot(
                date=obs_date,
                timestamp=timestamp,
                cruise_id=cruise.id,
                cruise_name=cruise.name,
                company="Costa Crociere",
                source_url=cruise.url,
                departure_date=target_date,
                status="not_found",
                available=False,
                error=(
                    f"Crociera {cruise_code or itinerary_id} ({target_date or 'auto'}) "
                    "non trovata tra le partenze attive su costacrociere.it."
                ),
            )

        price_eur = parse_eur_price(selected.get("price_EUR_anonymous"))
        if price_eur is None:
            price_eur = parse_eur_price(selected.get("price_EUR_anonymous_PROMO"))
        if price_eur is None:
            price_eur = parse_eur_price(selected.get("price_EUR_anonymous_MYCRUISE"))

        pkg_price = parse_eur_price(selected.get("solrPriceAirAndSea_EUR_anonymous"))
        if pkg_price is not None and price_eur is not None and pkg_price <= price_eur:
            pkg_price = None

        room_type_name = str(selected.get("roomTypeName_EUR_anonymous") or "").strip()
        cabin_prices = CabinPrices()
        if price_eur is not None:
            lowered = room_type_name.lower()
            if "interna" in lowered:
                cabin_prices.interior = price_eur
            elif "esterna" in lowered:
                cabin_prices.exterior = price_eur
            elif "balcone" in lowered:
                cabin_prices.balcony = price_eur
            elif "suite" in lowered:
                cabin_prices.suite = price_eur

        dep_date = str(selected.get("departureDate") or "")[:10] or target_date
        fare_type = self.detect_fare_type(selected, price_eur)

        return PriceSnapshot(
            date=obs_date,
            timestamp=timestamp,
            cruise_id=cruise.id,
            cruise_name=cruise.name,
            company="Costa Crociere",
            source_url=cruise.url,
            status="ok" if price_eur is not None else "sold_out",
            ship=str(selected.get("shipName") or "").strip() or None,
            departure_date=dep_date,
            departure_port=str(selected.get("departurePortName") or "").strip() or None,
            duration_nights=self.parse_nights(selected),
            price_eur=price_eur,
            cabin_prices=cabin_prices,
            package_price_eur=pkg_price,
            cabin_category=room_type_name or None,
            fare_type=fare_type,
            filling_rate=None,
            available=price_eur is not None,
        )

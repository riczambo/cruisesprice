"""Generic HTML/JSON-LD adapter with optional CSS selector support."""

from __future__ import annotations

import json
from typing import Any

from bs4 import BeautifulSoup
import requests

from ..models import CruiseConfig, PriceSnapshot
from .base import BaseAdapter, current_rome_date_and_iso, parse_eur_price


class GenericHtmlAdapter(BaseAdapter):
    """Extract EUR prices via CSS selector, JSON-LD, or meta price tags."""

    name = "generic"

    @staticmethod
    def extract_price_from_html(
        html: str, price_selector: str | None = None
    ) -> tuple[float | None, dict[str, Any]]:
        """Parse price and optional metadata from HTML."""
        soup = BeautifulSoup(html, "html.parser")
        info: dict[str, Any] = {"available": True, "ship": None}

        if price_selector:
            el = soup.select_one(price_selector)
            if el:
                parsed = parse_eur_price(el.get_text(" ", strip=True))
                if parsed is not None:
                    return parsed, info

        # JSON-LD Product / Offer
        for script in soup.find_all("script", attrs={"type": "application/ld+json"}):
            raw = script.string or script.get_text()
            if not raw:
                continue
            try:
                payload = json.loads(raw)
            except json.JSONDecodeError:
                continue
            nodes = payload.get("@graph", [payload]) if isinstance(payload, dict) else (
                payload if isinstance(payload, list) else []
            )
            for node in nodes:
                if not isinstance(node, dict):
                    continue
                offers = node.get("offers")
                if isinstance(offers, list) and offers:
                    offers = offers[0]
                if isinstance(offers, dict):
                    val = parse_eur_price(
                        offers.get("price") or offers.get("lowPrice")
                    )
                    avail = str(offers.get("availability") or "")
                    if "OutOfStock" in avail:
                        info["available"] = False
                    if val is not None:
                        return val, info

        # Meta tags
        for attr in (
            {"property": "product:price:amount"},
            {"property": "og:price:amount"},
            {"itemprop": "price"},
        ):
            tag = soup.find(attrs=attr)
            if tag:
                val = parse_eur_price(tag.get("content") or tag.get_text(" ", strip=True))
                if val is not None:
                    return val, info

        return None, info

    def fetch_snapshot(self, cruise: CruiseConfig) -> PriceSnapshot:
        obs_date, timestamp = current_rome_date_and_iso()
        try:
            resp = self.session.get(cruise.url, timeout=self.timeout)
        except requests.RequestException as exc:
            return PriceSnapshot(
                date=obs_date,
                timestamp=timestamp,
                cruise_id=cruise.id,
                cruise_name=cruise.name,
                company=cruise.company,
                source_url=cruise.url,
                departure_date=cruise.departure_date,
                status="error",
                available=False,
                error=f"Errore di rete: {exc}",
            )

        if resp.status_code in (401, 403, 429):
            return PriceSnapshot(
                date=obs_date,
                timestamp=timestamp,
                cruise_id=cruise.id,
                cruise_name=cruise.name,
                company=cruise.company,
                source_url=cruise.url,
                departure_date=cruise.departure_date,
                status="error",
                available=False,
                error=(
                    f"Richiesta bloccata dal sito (HTTP {resp.status_code}). "
                    "I siti diretti MSC/Costa applicano protezioni anti-bot su IP cloud: "
                    "usa un link crocierissime.it per questa crociera."
                ),
            )

        if not resp.ok:
            return PriceSnapshot(
                date=obs_date,
                timestamp=timestamp,
                cruise_id=cruise.id,
                cruise_name=cruise.name,
                company=cruise.company,
                source_url=cruise.url,
                departure_date=cruise.departure_date,
                status="error",
                available=False,
                error=f"HTTP {resp.status_code} durante il caricamento della pagina.",
            )

        price, info = self.extract_price_from_html(resp.text, cruise.price_selector)
        if price is None:
            return PriceSnapshot(
                date=obs_date,
                timestamp=timestamp,
                cruise_id=cruise.id,
                cruise_name=cruise.name,
                company=cruise.company,
                source_url=cruise.url,
                departure_date=cruise.departure_date,
                status="error",
                available=False,
                error=(
                    "Prezzo non trovato nell'HTML (la pagina potrebbe caricare i prezzi "
                    "solo via JavaScript o richiedere un 'price_selector' specifico)."
                ),
            )

        return PriceSnapshot(
            date=obs_date,
            timestamp=timestamp,
            cruise_id=cruise.id,
            cruise_name=cruise.name,
            company=cruise.company,
            source_url=cruise.url,
            departure_date=cruise.departure_date,
            status="ok",
            price_eur=price,
            available=info["available"],
        )

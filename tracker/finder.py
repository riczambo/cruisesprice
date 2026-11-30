"""Interactive CLI helper to find Crocierissime URLs and departure dates for MSC/Costa."""

from __future__ import annotations

import re
from typing import Any

from .adapters.base import build_http_session
from .adapters.crocierissime import CrocierissimeAdapter

COMPANY_PAGES = {
    "msc": "https://www.crocierissime.it/c-5-msc",
    "costa": "https://www.crocierissime.it/c-2-costa-crociere",
}

MONTH_PAGES = {
    "gennaio": "gennaio-01",
    "febbraio": "febbraio-02",
    "marzo": "marzo-03",
    "aprile": "aprile-04",
    "maggio": "maggio-05",
    "giugno": "giugno-06",
    "luglio": "luglio-07",
    "agosto": "agosto-08",
    "settembre": "settembre-09",
    "ottobre": "ottobre-10",
    "novembre": "novembre-11",
    "dicembre": "dicembre-12",
}


def find_cruise_offers(
    company: str | None = None,
    month: str | None = None,
    query: str | None = None,
    limit: int = 10,
) -> list[dict[str, Any]]:
    """Discover cruise offer URLs and their upcoming departures on Crocierissime."""
    session = build_http_session()
    adapter = CrocierissimeAdapter(session=session)
    backend_prefix, site_id = adapter._get_site_config()

    urls_to_scan: list[str] = []
    if month:
        slug = MONTH_PAGES.get(month.strip().lower(), month.strip().lower())
        urls_to_scan.append(f"https://www.crocierissime.it/offerte-crociere-mese/{slug}")
    elif company and company.strip().lower() in COMPANY_PAGES:
        urls_to_scan.append(COMPANY_PAGES[company.strip().lower()])
    else:
        urls_to_scan.extend(COMPANY_PAGES.values())

    offer_paths: list[str] = []
    seen: set[str] = set()
    for page_url in urls_to_scan:
        resp = session.get(page_url, timeout=20)
        resp.raise_for_status()
        for path in re.findall(r'href=["\'](/offerta-crociere/[^"\']+)["\']', resp.text):
            if path in seen:
                continue
            if company:
                c_low = company.strip().lower()
                if c_low == "msc" and "msc" not in path.lower():
                    continue
                if c_low == "costa" and "costa" not in path.lower():
                    continue
            if query and query.strip().lower() not in path.lower():
                continue
            seen.add(path)
            offer_paths.append(path)

    results: list[dict[str, Any]] = []
    for path in offer_paths[:limit]:
        full_url = f"https://www.crocierissime.it{path}"
        cid = adapter.extract_cruise_id(full_url)
        departures_summary: list[dict[str, Any]] = []
        if cid:
            dep_url = (
                f"https://www.crocierissime.it{backend_prefix}"
                f"/product/site/{site_id}/cruise/{cid}/departures"
            )
            try:
                dep_resp = session.get(
                    dep_url,
                    headers={"Accept": "application/json"},
                    timeout=15,
                )
                if dep_resp.ok and isinstance(dep_resp.json(), list):
                    for d in dep_resp.json():
                        if d.get("full"):
                            continue
                        price = ((d.get("bestPrice") or {}).get("cruise") or {}).get("price")
                        departures_summary.append(
                            {
                                "date": d.get("departureDate"),
                                "price_eur": price,
                            }
                        )
            except Exception:
                pass

        results.append(
            {
                "url": full_url,
                "cruise_id": cid,
                "slug": path.split("/")[-1],
                "departures": departures_summary,
            }
        )
    return results

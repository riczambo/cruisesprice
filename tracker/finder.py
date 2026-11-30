"""Interactive CLI helper to find official Costa and Crocierissime/MSC cruise URLs."""

from __future__ import annotations

import re
from typing import Any

from .adapters.base import build_http_session
from .adapters.costacrociere import COSTA_HEADERS, COSTA_SEARCH_URL
from .adapters.crocierissime import CrocierissimeAdapter

MONTH_NUMBER_MAP = {
    "gennaio": ("2027-01-01", "2027-01-31"),
    "febbraio": ("2027-02-01", "2027-02-28"),
    "marzo": ("2027-03-01", "2027-03-31"),
    "aprile": ("2027-04-01", "2027-04-30"),
    "maggio": ("2027-05-01", "2027-05-31"),
    "giugno": ("2027-06-01", "2027-06-30"),
    "luglio": ("2027-07-01", "2027-07-31"),
    "agosto": ("2027-08-01", "2027-08-31"),
    "settembre": ("2027-09-01", "2027-09-30"),
    "ottobre": ("2027-10-01", "2027-10-31"),
    "novembre": ("2027-11-01", "2027-11-30"),
    "dicembre": ("2027-12-01", "2027-12-31"),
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


def find_costa_official_cruises(
    month: str | None = None,
    query: str | None = None,
    limit: int = 10,
) -> list[dict[str, Any]]:
    """Search official Costa Crociere departures on www.costacrociere.it."""
    session = build_http_session()
    fq_parts: list[str] = []
    if month:
        key = month.strip().lower().split("-")[0]
        if key in MONTH_NUMBER_MAP:
            d_from, d_to = MONTH_NUMBER_MAP[key]
            fq_parts.append(f"departDate:[{d_from}T00:00:00Z TO {d_to}T23:59:59Z]")

    fq = " AND ".join(fq_parts) if fq_parts else "*:*"
    resp = session.get(
        COSTA_SEARCH_URL,
        params={"fq": fq, "rows": 50},
        headers=COSTA_HEADERS,
        timeout=20,
    )
    resp.raise_for_status()
    items = resp.json().get("searchResults") or []

    results: list[dict[str, Any]] = []
    q_low = query.strip().lower() if query else None
    for item in items:
        ship = str(item.get("shipName") or "")
        title = str(item.get("title") or "")
        port = str(item.get("departurePortName") or "")
        if q_low and q_low not in f"{ship} {title} {port}".lower():
            continue
        it_path = str(item.get("itineraryPath") or "").replace(
            "/content/costa/master_website/it_IT", ""
        )
        if not it_path.startswith("/"):
            continue
        dep_date = str(item.get("departureDate") or "")[:10]
        results.append(
            {
                "url": f"https://www.costacrociere.it{it_path}",
                "cruise_id": item.get("cruiseId"),
                "slug": f"{ship} — {title} ({port})",
                "departures": [
                    {"date": dep_date, "price_eur": item.get("price_EUR_anonymous")}
                ],
            }
        )
        if len(results) >= limit:
            break
    return results


def find_cruise_offers(
    company: str | None = None,
    month: str | None = None,
    query: str | None = None,
    limit: int = 10,
) -> list[dict[str, Any]]:
    """Discover cruise URLs (official Costa site for Costa; Crocierissime for MSC)."""
    if company and company.strip().lower() == "costa":
        return find_costa_official_cruises(month=month, query=query, limit=limit)

    session = build_http_session()
    adapter = CrocierissimeAdapter(session=session)
    backend_prefix, site_id = adapter._get_site_config()

    urls_to_scan: list[str] = []
    if month:
        slug = MONTH_PAGES.get(month.strip().lower(), month.strip().lower())
        urls_to_scan.append(f"https://www.crocierissime.it/offerte-crociere-mese/{slug}")
    elif company and company.strip().lower() == "msc":
        urls_to_scan.append("https://www.crocierissime.it/c-5-msc")
    else:
        urls_to_scan.append("https://www.crocierissime.it/c-5-msc")
        return find_costa_official_cruises(month=month, query=query, limit=max(1, limit // 2)) + _scan_crocierissime(
            session, adapter, backend_prefix, site_id, urls_to_scan, company, query, max(1, limit - limit // 2)
        )

    return _scan_crocierissime(
        session, adapter, backend_prefix, site_id, urls_to_scan, company, query, limit
    )


def _scan_crocierissime(
    session: Any,
    adapter: CrocierissimeAdapter,
    backend_prefix: str,
    site_id: str,
    urls_to_scan: list[str],
    company: str | None,
    query: str | None,
    limit: int,
) -> list[dict[str, Any]]:
    offer_paths: list[str] = []
    seen: set[str] = set()
    for page_url in urls_to_scan:
        resp = session.get(page_url, timeout=20)
        resp.raise_for_status()
        for path in re.findall(r'href=["\'](/offerta-crociere/[^"\']+)["\']', resp.text):
            if path in seen:
                continue
            if company and company.strip().lower() == "msc" and "msc" not in path.lower():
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

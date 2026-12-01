"""Configuration loader and validator for monitored cruises."""

from __future__ import annotations

import json
from pathlib import Path

from .models import CruiseConfig

DEFAULT_CONFIG_PATH = Path("config/cruises.json")


def load_cruises_config(path: Path | str = DEFAULT_CONFIG_PATH) -> list[CruiseConfig]:
    """Load and validate cruise definitions from JSON."""
    config_path = Path(path)
    if not config_path.exists():
        raise FileNotFoundError(f"File di configurazione non trovato: {config_path}")

    raw = json.loads(config_path.read_text(encoding="utf-8"))
    items = raw.get("cruises") if isinstance(raw, dict) else raw
    if not isinstance(items, list):
        raise ValueError("Il file di configurazione deve contenere una lista 'cruises'.")

    cruises: list[CruiseConfig] = []
    seen_ids: set[str] = set()
    for idx, item in enumerate(items):
        if not isinstance(item, dict):
            raise ValueError(f"Elemento crociera #{idx} non valido: atteso oggetto JSON.")
        cid = str(item.get("id", "")).strip()
        name = str(item.get("name", "")).strip()
        company = str(item.get("company", "")).strip()
        url = str(item.get("url", "")).strip()
        if not cid or not name or not url:
            raise ValueError(
                f"Elemento crociera #{idx} mancante di 'id', 'name' o 'url'."
            )
        if cid in seen_ids:
            raise ValueError(f"ID crociera duplicato in configurazione: '{cid}'.")
        seen_ids.add(cid)

        raw_sources = item.get("sources")
        sources: dict[str, str] = {}
        if isinstance(raw_sources, dict):
            for sk, sv in raw_sources.items():
                if sv:
                    sources[str(sk).strip().lower()] = str(sv).strip()

        cruises.append(
            CruiseConfig(
                id=cid,
                name=name,
                company=company or _infer_company(url),
                url=url,
                adapter=str(item.get("adapter") or "auto").strip().lower(),
                departure_date=(
                    str(item["departure_date"]).strip()
                    if item.get("departure_date")
                    else None
                ),
                offer_url=(
                    str(item["offer_url"]).strip()
                    if item.get("offer_url")
                    else None
                ),
                sources=sources,
                price_selector=(
                    str(item["price_selector"]).strip()
                    if item.get("price_selector")
                    else None
                ),
                notes=str(item.get("notes") or "").strip(),
                enabled=bool(item.get("enabled", True)),
            )
        )
    return cruises


def _infer_company(url: str) -> str:
    lowered = url.lower()
    if "msc" in lowered:
        return "MSC Crociere"
    if "costa" in lowered:
        return "Costa Crociere"
    return "Altra Compagnia"

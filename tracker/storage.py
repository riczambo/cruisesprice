"""Persistence layer for daily JSON history, CSV export, and GitHub Pages sync."""

from __future__ import annotations

import csv
from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
from typing import Any

from .models import CruiseConfig, PriceSnapshot

DEFAULT_DATA_DIR = Path("data")
DEFAULT_DOCS_DATA_DIR = Path("docs/data")

CSV_COLUMNS = [
    "date",
    "timestamp",
    "cruise_id",
    "cruise_name",
    "company",
    "ship",
    "departure_date",
    "departure_port",
    "duration_nights",
    "price_eur",
    "price_interior_eur",
    "price_exterior_eur",
    "price_balcony_eur",
    "price_suite_eur",
    "package_price_eur",
    "cabin_category",
    "fare_type",
    "filling_rate",
    "available",
    "status",
    "source_url",
    "error",
]


def load_history(history_path: Path) -> dict[str, Any]:
    """Load existing history.json or return an empty structure."""
    if not history_path.exists():
        return {"schema_version": 1, "updated_at": None, "cruises": {}}
    data = json.loads(history_path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or "cruises" not in data:
        return {"schema_version": 1, "updated_at": None, "cruises": {}}
    return data


def upsert_snapshot(
    history: dict[str, Any],
    cruise: CruiseConfig,
    snapshot: PriceSnapshot,
    source_snapshots: dict[str, PriceSnapshot] | None = None,
) -> dict[str, Any]:
    """Insert or update a daily snapshot (optionally multi-source) for a cruise."""
    cruises_map = history.setdefault("cruises", {})
    entry = cruises_map.get(cruise.id)
    if not isinstance(entry, dict):
        entry = {
            "id": cruise.id,
            "name": cruise.name,
            "company": snapshot.company or cruise.company,
            "url": cruise.url,
            "offer_url": cruise.offer_url or cruise.url,
            "sources": dict(cruise.sources),
            "departure_date": snapshot.departure_date or cruise.departure_date,
            "notes": cruise.notes,
            "enabled": cruise.enabled,
            "ship": snapshot.ship,
            "departure_port": snapshot.departure_port,
            "duration_nights": snapshot.duration_nights,
            "snapshots": [],
        }
        cruises_map[cruise.id] = entry
    else:
        entry["name"] = cruise.name
        entry["company"] = snapshot.company or cruise.company
        entry["url"] = cruise.url
        entry["offer_url"] = cruise.offer_url or cruise.url
        if cruise.sources:
            entry["sources"] = dict(cruise.sources)
        entry.pop("target_price_eur", None)
        entry["notes"] = cruise.notes
        entry["enabled"] = cruise.enabled
        if snapshot.departure_date or cruise.departure_date:
            entry["departure_date"] = snapshot.departure_date or cruise.departure_date
        if snapshot.ship:
            entry["ship"] = snapshot.ship
        if snapshot.departure_port:
            entry["departure_port"] = snapshot.departure_port
        if snapshot.duration_nights is not None:
            entry["duration_nights"] = snapshot.duration_nights

    snap_record: dict[str, Any] = {
        "date": snapshot.date,
        "timestamp": snapshot.timestamp,
        "price_eur": snapshot.price_eur,
        "cabin_prices": snapshot.cabin_prices.to_dict(),
        "package_price_eur": snapshot.package_price_eur,
        "cabin_category": snapshot.cabin_category,
        "fare_type": snapshot.fare_type,
        "filling_rate": snapshot.filling_rate,
        "available": snapshot.available,
        "status": snapshot.status,
        "error": snapshot.error,
    }

    if source_snapshots:
        sources_payload: dict[str, Any] = {}
        for src_key, s in source_snapshots.items():
            sources_payload[src_key] = {
                "price_eur": s.price_eur,
                "cabin_prices": s.cabin_prices.to_dict(),
                "fare_type": s.fare_type,
                "filling_rate": s.filling_rate,
                "available": s.available,
                "status": s.status,
                "url": s.source_url,
                "error": s.error,
            }
        snap_record["sources"] = sources_payload

    snapshots: list[dict[str, Any]] = entry.setdefault("snapshots", [])
    existing_idx = next(
        (i for i, s in enumerate(snapshots) if s.get("date") == snapshot.date),
        None,
    )
    if existing_idx is not None:
        existing_rec = snapshots[existing_idx]
        existing_status = existing_rec.get("status")
        # Preserve already-valid per-source entries if a later re-run had a transient error
        if source_snapshots and isinstance(existing_rec.get("sources"), dict):
            merged_sources = dict(existing_rec["sources"])
            for src_key, new_src in snap_record["sources"].items():
                old_src = merged_sources.get(src_key)
                if new_src.get("status") == "error" and isinstance(old_src, dict) and old_src.get("status") == "ok":
                    continue
                merged_sources[src_key] = new_src
            snap_record["sources"] = merged_sources
        if snapshot.status == "error" and existing_status == "ok":
            if source_snapshots:
                existing_rec["sources"] = snap_record["sources"]
            return history
        snapshots[existing_idx] = snap_record
    else:
        snapshots.append(snap_record)

    snapshots.sort(key=lambda s: str(s.get("date") or ""))
    history["updated_at"] = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
    return history


def export_history_to_csv(history: dict[str, Any], csv_path: Path) -> int:
    """Write flat CSV table of all snapshots (UTF-8 with BOM for Excel)."""
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    rows: list[dict[str, Any]] = []

    for cruise_id, cruise_data in (history.get("cruises") or {}).items():
        for snap in cruise_data.get("snapshots") or []:
            cabins = snap.get("cabin_prices") or {}
            rows.append(
                {
                    "date": snap.get("date"),
                    "timestamp": snap.get("timestamp"),
                    "cruise_id": cruise_id,
                    "cruise_name": cruise_data.get("name"),
                    "company": cruise_data.get("company"),
                    "ship": cruise_data.get("ship"),
                    "departure_date": cruise_data.get("departure_date"),
                    "departure_port": cruise_data.get("departure_port"),
                    "duration_nights": cruise_data.get("duration_nights"),
                    "price_eur": snap.get("price_eur"),
                    "price_interior_eur": cabins.get("interior"),
                    "price_exterior_eur": cabins.get("exterior"),
                    "price_balcony_eur": cabins.get("balcony"),
                    "price_suite_eur": cabins.get("suite"),
                    "package_price_eur": snap.get("package_price_eur"),
                    "cabin_category": snap.get("cabin_category"),
                    "fare_type": snap.get("fare_type"),
                    "filling_rate": snap.get("filling_rate"),
                    "available": snap.get("available"),
                    "status": snap.get("status"),
                    "source_url": cruise_data.get("url"),
                    "error": snap.get("error") or "",
                }
            )

    rows.sort(key=lambda r: (str(r.get("date") or ""), str(r.get("cruise_id") or "")))

    tmp_path = csv_path.with_suffix(".csv.tmp")
    with tmp_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        writer.writerows(rows)
    tmp_path.replace(csv_path)
    return len(rows)


def save_all(
    history: dict[str, Any],
    data_dir: Path = DEFAULT_DATA_DIR,
    docs_data_dir: Path | None = DEFAULT_DOCS_DATA_DIR,
) -> tuple[Path, Path]:
    """Persist history.json, prices.csv, and sync copies to docs/data/."""
    data_dir.mkdir(parents=True, exist_ok=True)
    history_path = data_dir / "history.json"
    csv_path = data_dir / "prices.csv"

    tmp_json = history_path.with_suffix(".json.tmp")
    tmp_json.write_text(
        json.dumps(history, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    tmp_json.replace(history_path)

    export_history_to_csv(history, csv_path)

    if docs_data_dir is not None:
        docs_data_dir.mkdir(parents=True, exist_ok=True)
        shutil.copy2(history_path, docs_data_dir / "history.json")
        shutil.copy2(csv_path, docs_data_dir / "prices.csv")

    return history_path, csv_path

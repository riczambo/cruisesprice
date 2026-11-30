"""Tests for JSON history persistence, idempotency, and CSV export."""

from __future__ import annotations

import csv
from pathlib import Path
import tempfile
import unittest

from tracker.models import CabinPrices, CruiseConfig, PriceSnapshot
from tracker.storage import load_history, save_all, upsert_snapshot


class TestStorage(unittest.TestCase):
    def test_upsert_idempotent_same_day_and_preserve_ok(self) -> None:
        cruise = CruiseConfig(
            id="costa-1",
            name="Costa Smeralda",
            company="Costa Crociere",
            url="https://www.crocierissime.it/offerta-crociere/example-123",
            departure_date="2027-07-15",
            target_price_eur=850.0,
        )
        history = {"schema_version": 1, "updated_at": None, "cruises": {}}

        snap1 = PriceSnapshot(
            date="2026-11-30",
            timestamp="2026-11-30T08:00:00Z",
            cruise_id="costa-1",
            cruise_name=cruise.name,
            company=cruise.company,
            source_url=cruise.url,
            status="ok",
            ship="Costa Smeralda",
            departure_date="2027-07-15",
            departure_port="Civitavecchia",
            duration_nights=8,
            price_eur=949.0,
            cabin_prices=CabinPrices(interior=949.0, balcony=1249.0),
        )
        upsert_snapshot(history, cruise, snap1)
        self.assertEqual(len(history["cruises"]["costa-1"]["snapshots"]), 1)

        # Transient error on same day must NOT overwrite valid ok snapshot
        snap_err = PriceSnapshot(
            date="2026-11-30",
            timestamp="2026-11-30T09:00:00Z",
            cruise_id="costa-1",
            cruise_name=cruise.name,
            company=cruise.company,
            source_url=cruise.url,
            status="error",
            available=False,
            error="Timeout",
        )
        upsert_snapshot(history, cruise, snap_err)
        self.assertEqual(len(history["cruises"]["costa-1"]["snapshots"]), 1)
        self.assertEqual(history["cruises"]["costa-1"]["snapshots"][0]["price_eur"], 949.0)

        # New day adds second point
        snap2 = PriceSnapshot(
            date="2026-12-01",
            timestamp="2026-12-01T08:00:00Z",
            cruise_id="costa-1",
            cruise_name=cruise.name,
            company=cruise.company,
            source_url=cruise.url,
            status="ok",
            price_eur=899.0,
            cabin_prices=CabinPrices(interior=899.0, balcony=1199.0),
        )
        upsert_snapshot(history, cruise, snap2)
        self.assertEqual(len(history["cruises"]["costa-1"]["snapshots"]), 2)

        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp) / "data"
            docs_dir = Path(tmp) / "docs_data"
            json_path, csv_path = save_all(history, data_dir=data_dir, docs_data_dir=docs_dir)

            self.assertTrue(json_path.exists())
            self.assertTrue(csv_path.exists())
            self.assertTrue((docs_dir / "history.json").exists())
            self.assertTrue((docs_dir / "prices.csv").exists())

            reloaded = load_history(json_path)
            self.assertEqual(len(reloaded["cruises"]["costa-1"]["snapshots"]), 2)

            with csv_path.open("r", encoding="utf-8-sig", newline="") as f:
                rows = list(csv.DictReader(f))
            self.assertEqual(len(rows), 2)
            self.assertEqual(rows[0]["price_eur"], "949.0")
            self.assertEqual(rows[1]["price_balcony_eur"], "1199.0")


if __name__ == "__main__":
    unittest.main()

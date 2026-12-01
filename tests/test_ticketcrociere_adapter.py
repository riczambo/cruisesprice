"""Tests for TicketcrociereAdapter and multi-source history merging."""

from __future__ import annotations

import unittest
from unittest.mock import MagicMock

from tracker.adapters.ticketcrociere import (
    TicketcrociereAdapter,
    parse_italian_short_date,
)
from tracker.models import CabinPrices, CruiseConfig, PriceSnapshot
from tracker.storage import upsert_snapshot


SAMPLE_TC_HTML = """
<!DOCTYPE html>
<html lang="it-IT">
<head>
  <script type="application/ld+json">
  {
    "@context": "https://schema.org",
    "@graph": [
      {
        "@type": "ItemList",
        "itemListElement": [
          {
            "@type": "ListItem",
            "position": 1,
            "item": {
              "@type": "Product",
              "name": "Costa Smeralda 15 lug 2027",
              "description": "Mediterraneo 7 notti da Civitavecchia",
              "url": "https://www.ticketcrociere.it/it/co/costa-crociere/croc/491/CIV07AD6/SM07270715",
              "offers": {
                "@type": "Offer",
                "priceCurrency": "EUR",
                "price": "949",
                "priceValidUntil": "2027-07-15",
                "availability": "https://schema.org/InStock"
              }
            }
          }
        ]
      }
    ]
  }
  </script>
</head>
<body></body>
</html>
"""


class TestTicketcrociereAdapter(unittest.TestCase):
    def test_parse_italian_short_date(self) -> None:
        self.assertEqual(parse_italian_short_date("15 lug 2027"), "2027-07-15")
        self.assertEqual(parse_italian_short_date("9 set 2027"), "2027-09-09")

    def test_fetch_snapshot_from_json_ld_itemlist(self) -> None:
        session = MagicMock()
        resp = MagicMock()
        resp.ok = True
        resp.raise_for_status = MagicMock()
        resp.text = SAMPLE_TC_HTML
        session.get.return_value = resp

        adapter = TicketcrociereAdapter(session=session)
        cruise = CruiseConfig(
            id="costa-smeralda-luglio-2027",
            name="Costa Smeralda",
            company="Costa Crociere",
            url="https://www.ticketcrociere.it/it/co/costa-crociere/na/costa-smeralda/luglio",
            departure_date="2027-07-15",
        )
        snap = adapter.fetch_snapshot(cruise)
        self.assertEqual(snap.status, "ok")
        self.assertEqual(snap.price_eur, 949.0)
        self.assertEqual(snap.cabin_prices.interior, 949.0)
        self.assertTrue(snap.available)
        self.assertIn("SM07270715", snap.source_url)

    def test_upsert_multi_source_preserves_valid_sources(self) -> None:
        cruise = CruiseConfig(
            id="costa-smeralda",
            name="Costa Smeralda",
            company="Costa Crociere",
            url="https://www.costacrociere.it/cruises/CIV07AD6/SM07270715.html",
            departure_date="2027-07-15",
            sources={
                "crocierissime": "https://www.crocierissime.it/offerta-crociere/example-1",
                "ticketcrociere": "https://www.ticketcrociere.it/it/co/costa-crociere/na/costa-smeralda/luglio",
                "costa": "https://www.costacrociere.it/cruises/CIV07AD6/SM07270715.html",
            },
        )
        history = {"schema_version": 1, "updated_at": None, "cruises": {}}
        s_croci = PriceSnapshot(
            date="2026-12-01",
            timestamp="2026-12-01T21:00:00Z",
            cruise_id="costa-smeralda",
            cruise_name="Costa Smeralda",
            company="Costa Crociere",
            source_url=cruise.sources["crocierissime"],
            status="ok",
            price_eur=949.0,
            cabin_prices=CabinPrices(interior=949.0, exterior=1129.0, balcony=1249.0, suite=2619.0),
        )
        s_ticke = PriceSnapshot(
            date="2026-12-01",
            timestamp="2026-12-01T21:00:00Z",
            cruise_id="costa-smeralda",
            cruise_name="Costa Smeralda",
            company="Costa Crociere",
            source_url=cruise.sources["ticketcrociere"],
            status="ok",
            price_eur=959.0,
            cabin_prices=CabinPrices(interior=959.0),
        )
        s_costa = PriceSnapshot(
            date="2026-12-01",
            timestamp="2026-12-01T21:00:00Z",
            cruise_id="costa-smeralda",
            cruise_name="Costa Smeralda",
            company="Costa Crociere",
            source_url=cruise.sources["costa"],
            status="ok",
            price_eur=949.0,
            cabin_prices=CabinPrices(interior=949.0),
        )
        upsert_snapshot(
            history,
            cruise,
            s_croci,
            source_snapshots={
                "crocierissime": s_croci,
                "ticketcrociere": s_ticke,
                "costa": s_costa,
            },
        )
        rec = history["cruises"]["costa-smeralda"]["snapshots"][0]
        self.assertEqual(rec["sources"]["crocierissime"]["cabin_prices"]["balcony"], 1249.0)
        self.assertEqual(rec["sources"]["ticketcrociere"]["price_eur"], 959.0)
        self.assertEqual(rec["sources"]["costa"]["price_eur"], 949.0)


if __name__ == "__main__":
    unittest.main()

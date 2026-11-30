"""Tests for CrocierissimeAdapter parsing and departure selection."""

from __future__ import annotations

import json
import unittest
from unittest.mock import MagicMock

from tracker.adapters.base import parse_eur_price
from tracker.adapters.crocierissime import CrocierissimeAdapter
from tracker.models import CruiseConfig


SAMPLE_HTML = """
<!DOCTYPE html>
<html lang="it">
<head>
  <title>Crociera Adriatico da Venezia, le 2027-07-18 di 879 € a bordo della MSC Armonia</title>
  <script type="application/ld+json">
  {
    "@context": "https://schema.org",
    "@graph": [
      {
        "@type": "Product",
        "name": "Crociera Adriatico",
        "description": "Prenota una crociera Adriatico di 8 notti di 879 € a bordo della MSC Armonia.",
        "brand": {"@type": "Brand", "name": "MSC Crociere"},
        "offers": {
          "@type": "Offer",
          "priceCurrency": "EUR",
          "price": 879,
          "priceValidUntil": "2027-07-18",
          "availability": "https://schema.org/InStock"
        }
      }
    ]
  }
  </script>
</head>
<body></body>
</html>
"""

SAMPLE_DEPARTURES = [
    {
        "idDepart": 1001,
        "departureDate": "2027-07-11",
        "full": False,
        "fillingRate": 70,
        "bestPrice": {
            "cruise": {"price": 739},
            "package": None,
            "detail": {"cabinGroupCode": "INTERIOR", "fareType": "BFPROMO"},
        },
        "cabins": [
            {"cabinType": 1, "full": False, "bestPrice": {"cruise": {"price": 739}}},
            {"cabinType": 3, "full": False, "bestPrice": {"cruise": {"price": 1209}}},
        ],
    },
    {
        "idDepart": 1002,
        "departureDate": "2027-07-18",
        "full": False,
        "fillingRate": 85,
        "bestPrice": {
            "cruise": {"price": 879},
            "package": {"price": 1499},
            "detail": {"cabinGroupCode": "INTERIOR", "fareType": "EARLYBKG"},
        },
        "cabins": [
            {"cabinType": 1, "full": False, "bestPrice": {"cruise": {"price": 879}}},
            {"cabinType": 2, "full": False, "bestPrice": {"cruise": {"price": 999}}},
            {"cabinType": 3, "full": False, "bestPrice": {"cruise": {"price": 1389}}},
            {"cabinType": 4, "full": False, "bestPrice": {"cruise": {"price": 1589}}},
        ],
    },
]


class TestCrocierissimeAdapter(unittest.TestCase):
    def test_parse_eur_price(self) -> None:
        self.assertEqual(parse_eur_price("879 €"), 879.0)
        self.assertEqual(parse_eur_price("1.249,50 €"), 1249.5)
        self.assertEqual(parse_eur_price("1.389 €"), 1389.0)
        self.assertIsNone(parse_eur_price(""))
        self.assertIsNone(parse_eur_price(None))

    def test_extract_cruise_id(self) -> None:
        url = "https://www.crocierissime.it/offerta-crociere/crociera-msc-msc-armonia-adriatico-9717826"
        self.assertEqual(CrocierissimeAdapter.extract_cruise_id(url), "9717826")

    def test_parse_html_metadata(self) -> None:
        meta = CrocierissimeAdapter.parse_html_metadata(SAMPLE_HTML)
        self.assertEqual(meta["company"], "MSC Crociere")
        self.assertEqual(meta["ship"], "MSC Armonia")
        self.assertEqual(meta["departure_port"], "Venezia")
        self.assertEqual(meta["duration_nights"], 8)
        self.assertEqual(meta["fallback_price"], 879.0)
        self.assertTrue(meta["available"])

    def test_fetch_snapshot_exact_departure(self) -> None:
        session = MagicMock()

        def fake_get(url: str, **kwargs):
            resp = MagicMock()
            resp.ok = True
            resp.raise_for_status = MagicMock()
            if "config.js" in url:
                resp.text = 'PUBLIC_SITES_BACKEND_URL: "/public-sites", SELF_IDENTIFIER: "abc-123"'
            elif "/departures" in url:
                resp.json.return_value = SAMPLE_DEPARTURES
            else:
                resp.text = SAMPLE_HTML
            return resp

        session.get.side_effect = fake_get
        adapter = CrocierissimeAdapter(session=session)
        cruise = CruiseConfig(
            id="msc-test",
            name="MSC Armonia Test",
            company="MSC Crociere",
            url="https://www.crocierissime.it/offerta-crociere/crociera-msc-msc-armonia-adriatico-9717826",
            departure_date="2027-07-18",
        )
        snap = adapter.fetch_snapshot(cruise)
        self.assertEqual(snap.status, "ok")
        self.assertEqual(snap.price_eur, 879.0)
        self.assertEqual(snap.package_price_eur, 1499.0)
        self.assertEqual(snap.cabin_prices.interior, 879.0)
        self.assertEqual(snap.cabin_prices.exterior, 999.0)
        self.assertEqual(snap.cabin_prices.balcony, 1389.0)
        self.assertEqual(snap.cabin_prices.suite, 1589.0)
        self.assertEqual(snap.filling_rate, 85)
        self.assertEqual(snap.departure_date, "2027-07-18")
        self.assertEqual(snap.ship, "MSC Armonia")

    def test_fetch_snapshot_missing_date_returns_not_found(self) -> None:
        session = MagicMock()

        def fake_get(url: str, **kwargs):
            resp = MagicMock()
            resp.ok = True
            resp.raise_for_status = MagicMock()
            if "config.js" in url:
                resp.text = 'PUBLIC_SITES_BACKEND_URL: "/public-sites", SELF_IDENTIFIER: "abc-123"'
            elif "/departures" in url:
                resp.json.return_value = SAMPLE_DEPARTURES
            else:
                resp.text = SAMPLE_HTML
            return resp

        session.get.side_effect = fake_get
        adapter = CrocierissimeAdapter(session=session)
        cruise = CruiseConfig(
            id="msc-missing",
            name="MSC Armonia Missing",
            company="MSC Crociere",
            url="https://www.crocierissime.it/offerta-crociere/crociera-msc-msc-armonia-adriatico-9717826",
            departure_date="2027-08-30",
        )
        snap = adapter.fetch_snapshot(cruise)
        self.assertEqual(snap.status, "not_found")
        self.assertFalse(snap.available)
        self.assertIsNone(snap.price_eur)


if __name__ == "__main__":
    unittest.main()

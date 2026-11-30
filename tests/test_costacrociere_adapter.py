"""Tests for official CostaCrociereAdapter."""

from __future__ import annotations

import unittest
from unittest.mock import MagicMock

from tracker.adapters.costacrociere import CostaCrociereAdapter
from tracker.models import CruiseConfig


SAMPLE_COSTA_RESULTS = [
    {
        "cruiseId": "SM07270715_CIV07AD6",
        "itineraryId": "CIV07AD6",
        "title": "Mediterraneo Occidentale da Civitavecchia | Roma",
        "shipName": "Costa Smeralda",
        "departureDate": "2027-07-15T00:00:00Z",
        "departurePortName": "Civitavecchia | Roma",
        "dayAndNightName": "8 giorni (7 notti)",
        "duration": "8",
        "price_EUR_anonymous": "949.0",
        "price_EUR_anonymous_PROMO": "949.0",
        "price_EUR_anonymous_MYCRUISE": "1099.0",
        "solrPriceAirAndSea_EUR_anonymous": "949.0",
        "roomTypeName_EUR_anonymous": "Cabina Interna",
    }
]


class TestCostaCrociereAdapter(unittest.TestCase):
    def test_parse_url_ids_and_infer_date(self) -> None:
        it_id, code = CostaCrociereAdapter.parse_url_ids(
            "https://www.costacrociere.it/cruises/CIV07AD6/SM07270715.html"
        )
        self.assertEqual(it_id, "CIV07AD6")
        self.assertEqual(code, "SM07270715")
        self.assertEqual(CostaCrociereAdapter.infer_date_from_code(code), "2027-07-15")

    def test_fetch_snapshot_official_costa(self) -> None:
        session = MagicMock()
        resp = MagicMock()
        resp.ok = True
        resp.raise_for_status = MagicMock()
        resp.json.return_value = {"results": "1", "searchResults": SAMPLE_COSTA_RESULTS}
        session.get.return_value = resp

        adapter = CostaCrociereAdapter(session=session)
        cruise = CruiseConfig(
            id="costa-smeralda",
            name="Costa Smeralda",
            company="Costa Crociere",
            url="https://www.costacrociere.it/cruises/CIV07AD6/SM07270715.html",
            departure_date="2027-07-15",
        )
        snap = adapter.fetch_snapshot(cruise)
        self.assertEqual(snap.status, "ok")
        self.assertEqual(snap.company, "Costa Crociere")
        self.assertEqual(snap.ship, "Costa Smeralda")
        self.assertEqual(snap.departure_date, "2027-07-15")
        self.assertEqual(snap.departure_port, "Civitavecchia | Roma")
        self.assertEqual(snap.duration_nights, 7)
        self.assertEqual(snap.price_eur, 949.0)
        self.assertEqual(snap.cabin_prices.interior, 949.0)
        self.assertEqual(snap.fare_type, "PROMO")
        self.assertIsNone(snap.package_price_eur)
        self.assertTrue(snap.available)


if __name__ == "__main__":
    unittest.main()

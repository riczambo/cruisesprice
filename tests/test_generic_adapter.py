"""Tests for GenericHtmlAdapter."""

from __future__ import annotations

import unittest
from unittest.mock import MagicMock

from tracker.adapters.generic import GenericHtmlAdapter
from tracker.models import CruiseConfig


class TestGenericHtmlAdapter(unittest.TestCase):
    def test_extract_css_selector_and_json_ld(self) -> None:
        html = '<html><body><span class="fare">1.149 €</span></body></html>'
        price, info = GenericHtmlAdapter.extract_price_from_html(html, ".fare")
        self.assertEqual(price, 1149.0)
        self.assertTrue(info["available"])

    def test_waf_block_returns_clear_error(self) -> None:
        session = MagicMock()
        resp = MagicMock()
        resp.status_code = 401
        resp.ok = False
        session.get.return_value = resp

        adapter = GenericHtmlAdapter(session=session)
        cruise = CruiseConfig(
            id="msc-direct",
            name="MSC Direct",
            company="MSC Crociere",
            url="https://www.msccrociere.it/cerca-crociera",
        )
        snap = adapter.fetch_snapshot(cruise)
        self.assertEqual(snap.status, "error")
        self.assertFalse(snap.available)
        self.assertIn("401", snap.error or "")


if __name__ == "__main__":
    unittest.main()

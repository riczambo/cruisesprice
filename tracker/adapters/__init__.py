"""Adapter selection registry."""

from __future__ import annotations

from urllib.parse import urlparse

import requests

from ..models import CruiseConfig
from .base import BaseAdapter
from .costacrociere import CostaCrociereAdapter
from .crocierissime import CrocierissimeAdapter
from .generic import GenericHtmlAdapter


def select_adapter(
    cruise: CruiseConfig,
    session: requests.Session | None = None,
) -> BaseAdapter:
    """Choose the appropriate scraper adapter for a cruise config."""
    kind = (cruise.adapter or "auto").lower()
    if kind == "auto":
        host = urlparse(cruise.url).netloc.lower()
        if "costacrociere.it" in host:
            kind = "costacrociere"
        elif "crocierissime.it" in host:
            kind = "crocierissime"
        else:
            kind = "generic"

    if kind == "costacrociere":
        return CostaCrociereAdapter(session=session)
    if kind == "crocierissime":
        return CrocierissimeAdapter(session=session)
    if kind in ("generic", "html", "msccrociere"):
        return GenericHtmlAdapter(session=session)

    raise ValueError(f"Adapter non supportato: '{cruise.adapter}'")

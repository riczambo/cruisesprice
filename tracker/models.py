"""Data models for cruise configuration and daily price snapshots."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass(slots=True)
class CruiseConfig:
    """Configuration for a single monitored cruise."""

    id: str
    name: str
    company: str
    url: str
    adapter: str = "auto"
    departure_date: str | None = None
    offer_url: str | None = None
    sources: dict[str, str] = field(default_factory=dict)
    price_selector: str | None = None
    notes: str = ""
    enabled: bool = True


@dataclass(slots=True)
class CabinPrices:
    """Best price per cabin category in EUR (cruise-only)."""

    interior: float | None = None
    exterior: float | None = None
    balcony: float | None = None
    suite: float | None = None

    def to_dict(self) -> dict[str, float | None]:
        return asdict(self)


@dataclass(slots=True)
class PriceSnapshot:
    """Single daily observation for a cruise."""

    date: str
    timestamp: str
    cruise_id: str
    cruise_name: str
    company: str
    source_url: str
    status: str  # "ok", "sold_out", "not_found", "error"
    ship: str | None = None
    departure_date: str | None = None
    departure_port: str | None = None
    duration_nights: int | None = None
    price_eur: float | None = None
    cabin_prices: CabinPrices = field(default_factory=CabinPrices)
    package_price_eur: float | None = None
    cabin_category: str | None = None
    fare_type: str | None = None
    filling_rate: int | None = None
    available: bool = True
    error: str | None = None

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["cabin_prices"] = self.cabin_prices.to_dict()
        return data

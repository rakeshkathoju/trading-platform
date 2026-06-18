"""
scanner/sector_strength.py
--------------------------
Fetch NSE sector/index data, calculate sector strength scores,
and identify the strongest (and weakest) sectors for the session.

NSE data source: nsepython (unofficial NSE REST wrapper) or direct
NSE API endpoints. Falls back gracefully if network is unavailable.

Sector strength score formula
-------------------------------
score = (0.4 * day_change_pct)
      + (0.3 * advance_decline_ratio_normalised)   # -1 to +1
      + (0.2 * relative_volume_ratio)               # vol / avg_vol, clipped
      + (0.1 * momentum_5d_pct)
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Dict, List, Optional

import httpx

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# NSE index-to-sector mapping
# Covers major NSE sectoral / thematic indices
# ---------------------------------------------------------------------------
NSE_SECTOR_INDICES: Dict[str, str] = {
    "NIFTY AUTO":           "Automobile",
    "NIFTY BANK":           "Banking",
    "NIFTY ENERGY":         "Energy",
    "NIFTY FIN SERVICE":    "Financial Services",
    "NIFTY FMCG":           "FMCG",
    "NIFTY IT":             "Information Technology",
    "NIFTY MEDIA":          "Media",
    "NIFTY METAL":          "Metals",
    "NIFTY PHARMA":         "Pharmaceuticals",
    "NIFTY PSU BANK":       "PSU Banks",
    "NIFTY REALTY":         "Realty",
    "NIFTY HEALTHCARE":     "Healthcare",
    "NIFTY INFRA":          "Infrastructure",
    "NIFTY COMMODITIES":    "Commodities",
    "NIFTY CONSUMPTION":    "Consumption",
    "NIFTY CPSE":           "CPSE",
    "NIFTY MNC":            "MNC",
    "NIFTY SERVICES":       "Services",
}

NSE_BASE_URL = "https://www.nseindia.com"
NSE_INDICES_URL = f"{NSE_BASE_URL}/api/allIndices"
NSE_INDEX_STOCKS_URL = f"{NSE_BASE_URL}/api/equity-stockIndices"

# NSE requires browser-like headers to avoid 401/403
_NSE_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) "
        "Chrome/120.0.0.0 Safari/537.36"
    ),
    "Accept": "application/json, text/plain, */*",
    "Accept-Language": "en-US,en;q=0.9",
    "Referer": "https://www.nseindia.com/",
}


# ---------------------------------------------------------------------------
# Data models
# ---------------------------------------------------------------------------

@dataclass
class SectorData:
    index_name: str
    sector_label: str
    last_price: float
    day_change: float
    day_change_pct: float
    prev_close: float
    open: float
    high: float
    low: float
    year_high: float
    year_low: float
    advances: int = 0
    declines: int = 0
    unchanged: int = 0
    total_stocks: int = 0
    momentum_5d_pct: float = 0.0
    relative_volume: float = 1.0
    strength_score: float = field(init=False, default=0.0)

    @property
    def advance_decline_ratio(self) -> Optional[float]:
        total = self.advances + self.declines
        if total == 0:
            return None
        return self.advances / total  # 0.0 – 1.0

    def compute_strength_score(self) -> float:
        ad_ratio = self.advance_decline_ratio
        ad_normalised = (ad_ratio * 2 - 1) if ad_ratio is not None else 0.0  # -1 to +1
        rel_vol_clipped = min(max(self.relative_volume - 1, -1.0), 1.0)

        score = (
            0.40 * self.day_change_pct
            + 0.30 * ad_normalised * 3     # scale to ~±3 range
            + 0.20 * rel_vol_clipped * 3
            + 0.10 * self.momentum_5d_pct
        )
        self.strength_score = round(score, 4)
        return self.strength_score


@dataclass
class SectorStrengthResult:
    sectors: List[SectorData]
    strongest: List[SectorData]
    weakest: List[SectorData]
    market_breadth: float           # overall advance/decline ratio 0–1
    fetched_at: str


# ---------------------------------------------------------------------------
# NSE data fetcher
# ---------------------------------------------------------------------------

class NSEClient:
    """Thin async HTTP client for NSE public APIs."""

    def __init__(self, timeout: float = 15.0):
        self._timeout = timeout
        self._client: Optional[httpx.AsyncClient] = None

    async def __aenter__(self) -> "NSEClient":
        self._client = httpx.AsyncClient(
            headers=_NSE_HEADERS,
            timeout=self._timeout,
            follow_redirects=True,
        )
        # Prime session cookies by hitting the homepage first
        try:
            await self._client.get(NSE_BASE_URL)
        except Exception as exc:
            logger.warning("NSE cookie priming failed: %s", exc)
        return self

    async def __aexit__(self, *args) -> None:
        if self._client:
            await self._client.aclose()

    async def get_all_indices(self) -> List[dict]:
        resp = await self._client.get(NSE_INDICES_URL)
        resp.raise_for_status()
        data = resp.json()
        return data.get("data", [])

    async def get_index_constituents(self, index_name: str) -> List[dict]:
        resp = await self._client.get(
            NSE_INDEX_STOCKS_URL,
            params={"index": index_name},
        )
        resp.raise_for_status()
        data = resp.json()
        return data.get("data", [])


# ---------------------------------------------------------------------------
# Core calculation helpers
# ---------------------------------------------------------------------------

def _parse_sector_data(raw: dict, sector_label: str) -> Optional[SectorData]:
    try:
        return SectorData(
            index_name=raw["index"],
            sector_label=sector_label,
            last_price=float(raw.get("last", 0)),
            day_change=float(raw.get("variation", 0)),
            day_change_pct=float(raw.get("percentChange", 0)),
            prev_close=float(raw.get("previousClose", 0)),
            open=float(raw.get("open", 0)),
            high=float(raw.get("high", 0)),
            low=float(raw.get("low", 0)),
            year_high=float(raw.get("yearHigh", 0)),
            year_low=float(raw.get("yearLow", 0)),
            advances=int(raw.get("advances", 0)),
            declines=int(raw.get("declines", 0)),
            unchanged=int(raw.get("unchanged", 0)),
        )
    except (KeyError, TypeError, ValueError) as exc:
        logger.debug("Failed to parse sector row %s: %s", raw.get("index"), exc)
        return None


def _normalise_scores(sectors: List[SectorData]) -> None:
    """Compute strength scores for every sector in-place."""
    for s in sectors:
        s.compute_strength_score()


def _market_breadth(sectors: List[SectorData]) -> float:
    total_advances = sum(s.advances for s in sectors)
    total_declines = sum(s.declines for s in sectors)
    total = total_advances + total_declines
    return round(total_advances / total, 4) if total > 0 else 0.5


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

async def fetch_sector_strength(top_n: int = 5) -> SectorStrengthResult:
    """
    Fetch NSE sectoral index data, score each sector, and return
    a SectorStrengthResult with ranked strongest/weakest sectors.

    Parameters
    ----------
    top_n : int
        Number of strongest (and weakest) sectors to surface.

    Returns
    -------
    SectorStrengthResult
    """
    from datetime import datetime, timezone

    sectors: List[SectorData] = []

    async with NSEClient() as nse:
        raw_indices = await nse.get_all_indices()

    index_lookup = {row["index"]: row for row in raw_indices}

    for index_name, sector_label in NSE_SECTOR_INDICES.items():
        raw = index_lookup.get(index_name)
        if raw is None:
            logger.debug("Index not found in NSE response: %s", index_name)
            continue
        sector = _parse_sector_data(raw, sector_label)
        if sector:
            sectors.append(sector)

    if not sectors:
        logger.warning("No NSE sector data fetched — returning empty result")

    _normalise_scores(sectors)

    sorted_sectors = sorted(sectors, key=lambda s: s.strength_score, reverse=True)

    return SectorStrengthResult(
        sectors=sorted_sectors,
        strongest=sorted_sectors[:top_n],
        weakest=sorted_sectors[-top_n:] if len(sorted_sectors) >= top_n else sorted_sectors,
        market_breadth=_market_breadth(sectors),
        fetched_at=datetime.now(timezone.utc).isoformat(),
    )


async def get_sector_constituents(index_name: str) -> List[dict]:
    """
    Return the constituent stocks for a given NSE sectoral index.

    Each dict includes: symbol, series, open, high, low, lastPrice,
    previousClose, pChange, totalTradedVolume, etc.
    """
    async with NSEClient() as nse:
        return await nse.get_index_constituents(index_name)


def get_strongest_sectors(result: SectorStrengthResult, n: int = 3) -> List[SectorData]:
    return result.strongest[:n]


def get_weakest_sectors(result: SectorStrengthResult, n: int = 3) -> List[SectorData]:
    return result.weakest[:n]

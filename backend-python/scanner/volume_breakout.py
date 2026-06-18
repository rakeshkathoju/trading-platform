"""
scanner/volume_breakout.py
--------------------------
Detect NSE stocks experiencing a volume breakout — unusually high
trading activity relative to their historical average, often a
precursor to significant price moves.

Breakout Classification
------------------------
STRONG_BREAKOUT  : rel_vol >= 3.0 AND price above resistance (52w high proximity)
VOLUME_SURGE     : rel_vol >= 2.0
ABOVE_AVERAGE    : rel_vol >= 1.5
NORMAL           : rel_vol < 1.5

Breakout Score
--------------
score = rel_vol_factor * price_action_factor * trend_alignment
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from enum import Enum
from typing import List, Optional

import httpx

logger = logging.getLogger(__name__)

NSE_BASE_URL = "https://www.nseindia.com"
NSE_MOST_ACTIVE_URL = f"{NSE_BASE_URL}/api/live-analysis-volume-gainers"
NSE_HISTORY_URL = f"{NSE_BASE_URL}/api/historical/cm/equity"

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

# Thresholds
_STRONG_BREAKOUT_REL_VOL  = 3.0
_VOLUME_SURGE_REL_VOL     = 2.0
_ABOVE_AVERAGE_REL_VOL    = 1.5
_NEAR_HIGH_PCT_THRESHOLD  = 3.0   # within 3 % of 52-week high
_LOOKBACK_DAYS            = 65    # fetch ~65 calendar days of history


# ---------------------------------------------------------------------------
# Data models
# ---------------------------------------------------------------------------

class BreakoutType(str, Enum):
    STRONG_BREAKOUT = "STRONG_BREAKOUT"
    VOLUME_SURGE    = "VOLUME_SURGE"
    ABOVE_AVERAGE   = "ABOVE_AVERAGE"
    NORMAL          = "NORMAL"


@dataclass
class VolumeBreakoutStock:
    symbol: str
    name: str
    sector: Optional[str]
    price: float
    change_pct: float
    volume: int
    avg_volume_20d: int
    relative_volume: float
    week_52_high: float
    week_52_low: float
    near_52w_high: bool
    above_vwap: bool
    price_trend: str        # "UP" | "DOWN" | "FLAT"
    breakout_type: BreakoutType
    breakout_score: float = field(init=False, default=0.0)

    def compute_breakout_score(self) -> float:
        rel_vol_factor  = math.log1p(max(self.relative_volume - 1, 0)) * 5
        price_factor    = 1.5 if self.near_52w_high else (1.0 if self.change_pct > 0 else 0.5)
        trend_factor    = 1.3 if self.price_trend == "UP" else (0.7 if self.price_trend == "DOWN" else 1.0)
        vwap_factor     = 1.2 if self.above_vwap else 0.9

        self.breakout_score = round(
            rel_vol_factor * price_factor * trend_factor * vwap_factor, 4
        )
        return self.breakout_score


@dataclass
class VolumeBreakoutResult:
    stocks: List[VolumeBreakoutStock]
    strong_breakouts: List[VolumeBreakoutStock]
    volume_surges: List[VolumeBreakoutStock]
    fetched_at: str


# ---------------------------------------------------------------------------
# Technical helpers
# ---------------------------------------------------------------------------

def _avg_volume(volumes: List[int], period: int = 20) -> int:
    if not volumes:
        return 0
    recent = volumes[-period:] if len(volumes) >= period else volumes
    return int(sum(recent) / len(recent))


def _price_trend(closes: List[float], short: int = 5, long: int = 20) -> str:
    if len(closes) < long:
        return "FLAT"
    sma_short = sum(closes[-short:]) / short
    sma_long  = sum(closes[-long:])  / long
    if sma_short > sma_long * 1.01:
        return "UP"
    if sma_short < sma_long * 0.99:
        return "DOWN"
    return "FLAT"


def _classify_breakout(rel_vol: float, near_high: bool) -> BreakoutType:
    if rel_vol >= _STRONG_BREAKOUT_REL_VOL and near_high:
        return BreakoutType.STRONG_BREAKOUT
    if rel_vol >= _VOLUME_SURGE_REL_VOL:
        return BreakoutType.VOLUME_SURGE
    if rel_vol >= _ABOVE_AVERAGE_REL_VOL:
        return BreakoutType.ABOVE_AVERAGE
    return BreakoutType.NORMAL


def _is_near_high(price: float, week_52_high: float) -> bool:
    if week_52_high <= 0:
        return False
    return ((week_52_high - price) / week_52_high) * 100 <= _NEAR_HIGH_PCT_THRESHOLD


# ---------------------------------------------------------------------------
# NSE data helpers
# ---------------------------------------------------------------------------

async def _prime_session(client: httpx.AsyncClient) -> None:
    try:
        await client.get(NSE_BASE_URL)
    except Exception as exc:
        logger.warning("NSE session priming failed: %s", exc)


async def _fetch_most_active(client: httpx.AsyncClient) -> List[dict]:
    try:
        resp = await client.get(NSE_MOST_ACTIVE_URL)
        resp.raise_for_status()
        return resp.json().get("data", [])
    except Exception as exc:
        logger.error("Failed to fetch NSE most-active stocks: %s", exc)
        return []


async def _fetch_historical(
    client: httpx.AsyncClient,
    symbol: str,
    days: int = _LOOKBACK_DAYS,
) -> tuple[List[float], List[int]]:
    from datetime import date, timedelta

    to_date   = date.today()
    from_date = to_date - timedelta(days=days)

    try:
        resp = await client.get(
            NSE_HISTORY_URL,
            params={
                "symbol": symbol,
                "series": "EQ",
                "from": from_date.strftime("%d-%m-%Y"),
                "to":   to_date.strftime("%d-%m-%Y"),
            },
        )
        resp.raise_for_status()
        rows    = resp.json().get("data", [])
        closes  = [float(r["CH_CLOSING_PRICE"]) for r in rows if "CH_CLOSING_PRICE" in r]
        volumes = [int(r.get("CH_TOT_TRADED_QTY", 0)) for r in rows]
        return closes, volumes
    except Exception as exc:
        logger.debug("Historical fetch failed for %s: %s", symbol, exc)
        return [], []


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

async def scan_volume_breakouts(
    min_rel_vol: float = 1.5,
    min_price: float = 20.0,
    min_volume: int = 200_000,
    top_n: int = 30,
) -> VolumeBreakoutResult:
    """
    Scan NSE for stocks with abnormal volume activity.

    Parameters
    ----------
    min_rel_vol : Minimum relative volume (vs 20d average) to include
    min_price   : Minimum price filter
    min_volume  : Minimum absolute volume filter
    top_n       : Maximum results to return

    Returns
    -------
    VolumeBreakoutResult ranked by breakout_score descending
    """
    from datetime import datetime, timezone

    results: List[VolumeBreakoutStock] = []

    async with httpx.AsyncClient(headers=_NSE_HEADERS, timeout=20.0, follow_redirects=True) as client:
        await _prime_session(client)
        active_stocks = await _fetch_most_active(client)

        for row in active_stocks:
            symbol = row.get("symbol", "")
            price  = float(row.get("ltp", 0) or 0)
            volume = int(row.get("totalTradedVolume", 0) or 0)

            if price < min_price or volume < min_volume:
                continue

            closes, volumes = await _fetch_historical(client, symbol)
            if len(closes) < 20:
                continue

            avg_vol  = _avg_volume(volumes)
            rel_vol  = round(volume / avg_vol, 4) if avg_vol > 0 else 1.0

            if rel_vol < min_rel_vol:
                continue

            week_52_high = float(row.get("52wH", 0) or 0)
            week_52_low  = float(row.get("52wL", 0) or 0)
            near_high    = _is_near_high(price, week_52_high)
            trend        = _price_trend(closes)

            # Simple VWAP proxy: compare current price vs 20-day average close
            vwap_proxy  = sum(closes[-20:]) / 20 if len(closes) >= 20 else price
            above_vwap  = price > vwap_proxy

            breakout_type = _classify_breakout(rel_vol, near_high)

            stock = VolumeBreakoutStock(
                symbol=symbol,
                name=row.get("companyName", symbol),
                sector=None,  # enriched downstream if needed
                price=price,
                change_pct=float(row.get("pChange", 0) or 0),
                volume=volume,
                avg_volume_20d=avg_vol,
                relative_volume=rel_vol,
                week_52_high=week_52_high,
                week_52_low=week_52_low,
                near_52w_high=near_high,
                above_vwap=above_vwap,
                price_trend=trend,
                breakout_type=breakout_type,
            )
            stock.compute_breakout_score()
            results.append(stock)

    ranked = sorted(results, key=lambda s: s.breakout_score, reverse=True)[:top_n]

    return VolumeBreakoutResult(
        stocks=ranked,
        strong_breakouts=[s for s in ranked if s.breakout_type == BreakoutType.STRONG_BREAKOUT],
        volume_surges=[s for s in ranked if s.breakout_type == BreakoutType.VOLUME_SURGE],
        fetched_at=datetime.now(timezone.utc).isoformat(),
    )


def filter_by_breakout_type(
    result: VolumeBreakoutResult,
    breakout_type: BreakoutType,
) -> List[VolumeBreakoutStock]:
    return [s for s in result.stocks if s.breakout_type == breakout_type]

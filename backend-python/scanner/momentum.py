"""
scanner/momentum.py
-------------------
Fetch NSE stock data and calculate momentum scores to identify
the strongest momentum stocks across the market.

Momentum Score Formula
-----------------------
A composite score derived from:
  - Short-term price momentum  (1-day, 5-day % change)
  - Medium-term momentum       (20-day, 60-day % change)
  - RSI(14)                    - relative strength
  - Rate of Change (ROC)       - price velocity
  - Volume confirmation        - momentum backed by volume

Score = w1*roc_20 + w2*rsi_score + w3*change_1d + w4*change_5d + w5*vol_confirmation
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

import httpx

logger = logging.getLogger(__name__)

NSE_BASE_URL = "https://www.nseindia.com"
NSE_GAINERS_URL = f"{NSE_BASE_URL}/api/live-analysis-variations"
NSE_QUOTE_URL = f"{NSE_BASE_URL}/api/quote-equity"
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

# Momentum score weights
_W_ROC20    = 0.30
_W_RSI      = 0.25
_W_CHANGE1D = 0.20
_W_CHANGE5D = 0.15
_W_VOL      = 0.10


# ---------------------------------------------------------------------------
# Data models
# ---------------------------------------------------------------------------

@dataclass
class MomentumStock:
    symbol: str
    name: str
    sector: Optional[str]
    price: float
    change_1d_pct: float
    change_5d_pct: float
    change_20d_pct: float
    change_60d_pct: float
    rsi_14: Optional[float]
    roc_20: Optional[float]
    volume: int
    avg_volume_20d: int
    relative_volume: float
    momentum_score: float = field(init=False, default=0.0)

    def compute_momentum_score(self) -> float:
        rsi = self.rsi_14 if self.rsi_14 is not None else 50.0
        roc = self.roc_20 if self.roc_20 is not None else 0.0

        # Normalise RSI: map 50→0, 70→+1, 30→-1  (clipped)
        rsi_score = max(-3.0, min(3.0, (rsi - 50) / 20))

        # Volume confirmation: relative_volume above 1 boosts score
        vol_score = math.log1p(max(self.relative_volume - 1, 0))

        self.momentum_score = round(
            _W_ROC20    * roc
            + _W_RSI      * rsi_score * 10   # scale to ~±10 range
            + _W_CHANGE1D * self.change_1d_pct
            + _W_CHANGE5D * self.change_5d_pct
            + _W_VOL      * vol_score * 5,
            4,
        )
        return self.momentum_score


@dataclass
class MomentumResult:
    stocks: List[MomentumStock]
    top_momentum: List[MomentumStock]
    fetched_at: str


# ---------------------------------------------------------------------------
# Technical indicator helpers (operate on plain close-price lists)
# ---------------------------------------------------------------------------

def _rsi(closes: List[float], period: int = 14) -> Optional[float]:
    if len(closes) < period + 1:
        return None
    gains, losses = [], []
    for i in range(1, len(closes)):
        delta = closes[i] - closes[i - 1]
        gains.append(max(delta, 0))
        losses.append(max(-delta, 0))
    avg_gain = sum(gains[-period:]) / period
    avg_loss = sum(losses[-period:]) / period
    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return round(100 - 100 / (1 + rs), 2)


def _roc(closes: List[float], period: int = 20) -> Optional[float]:
    if len(closes) < period + 1:
        return None
    return round((closes[-1] - closes[-(period + 1)]) / closes[-(period + 1)] * 100, 4)


def _pct_change(closes: List[float], lookback: int) -> Optional[float]:
    if len(closes) < lookback + 1:
        return None
    return round((closes[-1] - closes[-(lookback + 1)]) / closes[-(lookback + 1)] * 100, 4)


def _avg_volume(volumes: List[int], period: int = 20) -> int:
    if not volumes:
        return 0
    recent = volumes[-period:] if len(volumes) >= period else volumes
    return int(sum(recent) / len(recent))


# ---------------------------------------------------------------------------
# NSE data helpers
# ---------------------------------------------------------------------------

async def _prime_session(client: httpx.AsyncClient) -> None:
    try:
        await client.get(NSE_BASE_URL)
    except Exception as exc:
        logger.warning("NSE session priming failed: %s", exc)


async def _fetch_nse_gainers(client: httpx.AsyncClient, market: str = "allSec") -> List[dict]:
    """
    Fetch today's top price movers from NSE.
    market options: 'allSec', 'nifty500', 'nifty200', 'nifty100'
    """
    try:
        resp = await client.get(NSE_GAINERS_URL, params={"index": market, "type": "gainers"})
        resp.raise_for_status()
        return resp.json().get("NIFTY", {}).get("data", [])
    except Exception as exc:
        logger.error("Failed to fetch NSE gainers: %s", exc)
        return []


async def _fetch_historical_closes(
    client: httpx.AsyncClient,
    symbol: str,
    series: str = "EQ",
    days: int = 65,
) -> Tuple[List[float], List[int]]:
    """
    Fetch daily close prices and volumes for a symbol.
    Returns (closes, volumes) lists ordered oldest → newest.
    """
    from datetime import date, timedelta

    to_date = date.today()
    from_date = to_date - timedelta(days=days)

    try:
        resp = await client.get(
            NSE_HISTORY_URL,
            params={
                "symbol": symbol,
                "series": series,
                "from": from_date.strftime("%d-%m-%Y"),
                "to": to_date.strftime("%d-%m-%Y"),
            },
        )
        resp.raise_for_status()
        rows = resp.json().get("data", [])
        closes = [float(r["CH_CLOSING_PRICE"]) for r in rows if "CH_CLOSING_PRICE" in r]
        volumes = [int(r.get("CH_TOT_TRADED_QTY", 0)) for r in rows]
        return closes, volumes
    except Exception as exc:
        logger.debug("Historical fetch failed for %s: %s", symbol, exc)
        return [], []


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

async def scan_momentum_stocks(
    universe: str = "allSec",
    top_n: int = 20,
    min_price: float = 50.0,
    min_volume: int = 100_000,
) -> MomentumResult:
    """
    Scan NSE stocks for momentum signals.

    Parameters
    ----------
    universe    : NSE universe filter ('allSec', 'nifty500', etc.)
    top_n       : Number of top momentum stocks to return
    min_price   : Minimum stock price filter (filters out penny stocks)
    min_volume  : Minimum traded volume filter

    Returns
    -------
    MomentumResult with ranked momentum stocks
    """
    from datetime import datetime, timezone

    momentum_stocks: List[MomentumStock] = []

    async with httpx.AsyncClient(headers=_NSE_HEADERS, timeout=20.0, follow_redirects=True) as client:
        await _prime_session(client)
        gainers = await _fetch_nse_gainers(client, universe)

        for row in gainers:
            symbol = row.get("symbol", "")
            price = float(row.get("ltp", 0) or 0)
            volume = int(row.get("tradedQuantity", 0) or 0)

            if price < min_price or volume < min_volume:
                continue

            closes, volumes = await _fetch_historical_closes(client, symbol)
            if len(closes) < 21:
                continue

            avg_vol = _avg_volume(volumes)
            rel_vol = round(volume / avg_vol, 4) if avg_vol > 0 else 1.0

            stock = MomentumStock(
                symbol=symbol,
                name=row.get("companyName", symbol),
                sector=row.get("industryInfo", {}).get("sector") if isinstance(row.get("industryInfo"), dict) else None,
                price=price,
                change_1d_pct=float(row.get("pChange", 0) or 0),
                change_5d_pct=_pct_change(closes, 5) or 0.0,
                change_20d_pct=_pct_change(closes, 20) or 0.0,
                change_60d_pct=_pct_change(closes, 60) or 0.0,
                rsi_14=_rsi(closes),
                roc_20=_roc(closes),
                volume=volume,
                avg_volume_20d=avg_vol,
                relative_volume=rel_vol,
            )
            stock.compute_momentum_score()
            momentum_stocks.append(stock)

    ranked = sorted(momentum_stocks, key=lambda s: s.momentum_score, reverse=True)

    return MomentumResult(
        stocks=ranked,
        top_momentum=ranked[:top_n],
        fetched_at=datetime.now(timezone.utc).isoformat(),
    )


def get_strongest_stocks(result: MomentumResult, n: int = 10) -> List[MomentumStock]:
    return result.top_momentum[:n]

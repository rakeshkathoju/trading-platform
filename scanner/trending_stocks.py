"""
scanner/trending_stocks.py
--------------------------
Identify the strongest trending NSE stocks by combining:
  - Price trend alignment (above key moving averages)
  - ADX (Average Directional Index) for trend strength
  - Higher highs / higher lows pattern detection
  - Sector strength alignment (stocks in strong sectors get a boost)
  - Relative strength vs NIFTY 50 benchmark

Trend Score
-----------
score = (0.30 * adx_score)
      + (0.25 * ma_alignment_score)
      + (0.20 * relative_strength_vs_nifty)
      + (0.15 * hh_hl_score)
      + (0.10 * sector_strength_alignment)

Trend Classification
--------------------
STRONG_UPTREND   : score >= 7  AND ADX >= 25 AND above all MAs
UPTREND          : score >= 4
SIDEWAYS         : -4 < score < 4
DOWNTREND        : score <= -4
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from enum import Enum
from typing import Dict, List, Optional, Tuple

import httpx

logger = logging.getLogger(__name__)

NSE_BASE_URL    = "https://www.nseindia.com"
NSE_HISTORY_URL = f"{NSE_BASE_URL}/api/historical/cm/equity"
NSE_INDICES_URL = f"{NSE_BASE_URL}/api/allIndices"
NSE_MARKET_URL  = f"{NSE_BASE_URL}/api/equity-stockIndices"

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

# Moving average periods to check for alignment
MA_PERIODS = [20, 50, 200]

# ADX calculation period
ADX_PERIOD = 14

# Lookback days for history (need ~250 trading days ≈ 350 calendar days for 200 MA)
HISTORY_DAYS = 360


# ---------------------------------------------------------------------------
# Data models
# ---------------------------------------------------------------------------

class TrendDirection(str, Enum):
    STRONG_UPTREND = "STRONG_UPTREND"
    UPTREND        = "UPTREND"
    SIDEWAYS       = "SIDEWAYS"
    DOWNTREND      = "DOWNTREND"


@dataclass
class TrendingStock:
    symbol: str
    name: str
    sector: Optional[str]
    price: float
    change_pct: float
    adx: Optional[float]
    ma_20: Optional[float]
    ma_50: Optional[float]
    ma_200: Optional[float]
    above_ma20: bool
    above_ma50: bool
    above_ma200: bool
    rs_vs_nifty: Optional[float]        # relative strength vs NIFTY 50 (20-day)
    hh_hl_count: int                    # consecutive higher highs + higher lows count
    sector_strength_score: float        # from sector_strength module
    trend_direction: TrendDirection
    trend_score: float = field(init=False, default=0.0)

    def compute_trend_score(self) -> float:
        adx_score = min((self.adx or 0) / 10, 3.0)  # normalise 0–30+  → 0–3

        ma_alignment = sum([self.above_ma20, self.above_ma50, self.above_ma200])
        ma_score = ma_alignment  # 0, 1, 2, or 3

        rs_score = min(max(self.rs_vs_nifty or 0, -3.0), 3.0)

        hh_hl_score = math.log1p(self.hh_hl_count)

        sector_boost = max(min(self.sector_strength_score / 3, 1.0), -1.0)

        self.trend_score = round(
            0.30 * adx_score
            + 0.25 * ma_score
            + 0.20 * rs_score
            + 0.15 * hh_hl_score
            + 0.10 * sector_boost * 5,
            4,
        )
        return self.trend_score


@dataclass
class TrendingResult:
    stocks: List[TrendingStock]
    strong_uptrends: List[TrendingStock]
    uptrends: List[TrendingStock]
    nifty_50_change_pct: float
    fetched_at: str


# ---------------------------------------------------------------------------
# Technical indicator helpers
# ---------------------------------------------------------------------------

def _sma(values: List[float], period: int) -> Optional[float]:
    if len(values) < period:
        return None
    return sum(values[-period:]) / period


def _ema(values: List[float], period: int) -> Optional[float]:
    if len(values) < period:
        return None
    k = 2 / (period + 1)
    ema = sum(values[:period]) / period
    for v in values[period:]:
        ema = v * k + ema * (1 - k)
    return round(ema, 4)


def _adx(highs: List[float], lows: List[float], closes: List[float], period: int = 14) -> Optional[float]:
    """Compute ADX using Wilder smoothing."""
    n = len(closes)
    if n < period * 2 + 1:
        return None

    tr_list, pdm_list, ndm_list = [], [], []
    for i in range(1, n):
        tr  = max(highs[i] - lows[i], abs(highs[i] - closes[i - 1]), abs(lows[i] - closes[i - 1]))
        pdm = max(highs[i] - highs[i - 1], 0) if highs[i] - highs[i - 1] > lows[i - 1] - lows[i] else 0
        ndm = max(lows[i - 1] - lows[i], 0) if lows[i - 1] - lows[i] > highs[i] - highs[i - 1] else 0
        tr_list.append(tr)
        pdm_list.append(pdm)
        ndm_list.append(ndm)

    def _wilder_smooth(data: List[float], p: int) -> List[float]:
        smoothed = [sum(data[:p])]
        for v in data[p:]:
            smoothed.append(smoothed[-1] - smoothed[-1] / p + v)
        return smoothed

    atr  = _wilder_smooth(tr_list,  period)
    pdi_ = _wilder_smooth(pdm_list, period)
    ndi_ = _wilder_smooth(ndm_list, period)

    dx_list = []
    for a, p, nd in zip(atr, pdi_, ndi_):
        if a == 0:
            continue
        pdi = 100 * p / a
        ndi = 100 * nd / a
        diff = abs(pdi - ndi)
        summ = pdi + ndi
        dx_list.append(100 * diff / summ if summ > 0 else 0)

    if len(dx_list) < period:
        return None

    adx = sum(dx_list[:period]) / period
    for dx in dx_list[period:]:
        adx = (adx * (period - 1) + dx) / period

    return round(adx, 2)


def _relative_strength(stock_closes: List[float], bench_closes: List[float], period: int = 20) -> Optional[float]:
    if len(stock_closes) < period + 1 or len(bench_closes) < period + 1:
        return None
    stock_ret = (stock_closes[-1] - stock_closes[-(period + 1)]) / stock_closes[-(period + 1)]
    bench_ret = (bench_closes[-1] - bench_closes[-(period + 1)]) / bench_closes[-(period + 1)]
    return round((stock_ret - bench_ret) * 100, 4)


def _count_hh_hl(closes: List[float], window: int = 10) -> int:
    """Count consecutive higher highs and higher lows in the recent window."""
    if len(closes) < window + 1:
        return 0
    recent = closes[-(window + 1):]
    count = 0
    for i in range(1, len(recent)):
        if recent[i] > recent[i - 1]:
            count += 1
    return count


def _classify_trend(score: float, adx: Optional[float], above_all_ma: bool) -> TrendDirection:
    if score >= 7 and (adx or 0) >= 25 and above_all_ma:
        return TrendDirection.STRONG_UPTREND
    if score >= 4:
        return TrendDirection.UPTREND
    if score <= -4:
        return TrendDirection.DOWNTREND
    return TrendDirection.SIDEWAYS


# ---------------------------------------------------------------------------
# NSE data helpers
# ---------------------------------------------------------------------------

async def _prime_session(client: httpx.AsyncClient) -> None:
    try:
        await client.get(NSE_BASE_URL)
    except Exception as exc:
        logger.warning("NSE session priming failed: %s", exc)


async def _fetch_nifty50_universe(client: httpx.AsyncClient) -> List[dict]:
    try:
        resp = await client.get(NSE_MARKET_URL, params={"index": "NIFTY 50"})
        resp.raise_for_status()
        return resp.json().get("data", [])
    except Exception as exc:
        logger.error("Failed to fetch NIFTY 50 universe: %s", exc)
        return []


async def _fetch_nifty500_universe(client: httpx.AsyncClient) -> List[dict]:
    try:
        resp = await client.get(NSE_MARKET_URL, params={"index": "NIFTY 500"})
        resp.raise_for_status()
        return resp.json().get("data", [])
    except Exception as exc:
        logger.error("Failed to fetch NIFTY 500 universe: %s", exc)
        return []


async def _fetch_ohlc_history(
    client: httpx.AsyncClient,
    symbol: str,
    days: int = HISTORY_DAYS,
) -> Tuple[List[float], List[float], List[float], List[float]]:
    """Returns (opens, highs, lows, closes) ordered oldest → newest."""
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
        rows = resp.json().get("data", [])
        opens  = [float(r.get("CH_OPENING_PRICE",  r.get("CH_CLOSING_PRICE", 0))) for r in rows]
        highs  = [float(r.get("CH_TRADE_HIGH_PRICE", 0)) for r in rows]
        lows   = [float(r.get("CH_TRADE_LOW_PRICE",  0)) for r in rows]
        closes = [float(r["CH_CLOSING_PRICE"]) for r in rows if "CH_CLOSING_PRICE" in r]
        return opens, highs, lows, closes
    except Exception as exc:
        logger.debug("OHLC fetch failed for %s: %s", symbol, exc)
        return [], [], [], []


async def _fetch_nifty50_closes(client: httpx.AsyncClient, days: int = 30) -> List[float]:
    _, _, _, closes = await _fetch_ohlc_history(client, "NIFTY 50", days=days + 10)
    return closes


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

async def scan_trending_stocks(
    universe: str = "nifty500",
    top_n: int = 20,
    direction: TrendDirection = TrendDirection.UPTREND,
    sector_scores: Optional[Dict[str, float]] = None,
) -> TrendingResult:
    """
    Scan NSE stocks and rank them by trend strength.

    Parameters
    ----------
    universe       : 'nifty50' or 'nifty500'
    top_n          : Maximum results to return
    direction      : Minimum trend direction to include in results
    sector_scores  : Optional dict {sector_label: strength_score} from
                     sector_strength.fetch_sector_strength() for alignment boost

    Returns
    -------
    TrendingResult ranked by trend_score descending
    """
    from datetime import datetime, timezone

    sector_scores = sector_scores or {}
    trending: List[TrendingStock] = []

    async with httpx.AsyncClient(headers=_NSE_HEADERS, timeout=25.0, follow_redirects=True) as client:
        await _prime_session(client)

        if universe == "nifty50":
            universe_stocks = await _fetch_nifty50_universe(client)
        else:
            universe_stocks = await _fetch_nifty500_universe(client)

        nifty50_closes = await _fetch_nifty50_closes(client, days=30)
        nifty50_change_pct = (
            round((nifty50_closes[-1] - nifty50_closes[0]) / nifty50_closes[0] * 100, 2)
            if len(nifty50_closes) >= 2 else 0.0
        )

        for row in universe_stocks:
            symbol = row.get("symbol", "")
            price  = float(row.get("lastPrice", 0) or 0)
            if price <= 0:
                continue

            _, highs, lows, closes = await _fetch_ohlc_history(client, symbol)
            if len(closes) < 60:
                continue

            ma20  = _sma(closes, 20)
            ma50  = _sma(closes, 50)
            ma200 = _sma(closes, 200)

            above_ma20  = price > ma20  if ma20  else False
            above_ma50  = price > ma50  if ma50  else False
            above_ma200 = price > ma200 if ma200 else False

            adx = _adx(highs, lows, closes, ADX_PERIOD)
            rs  = _relative_strength(closes, nifty50_closes)
            hh_hl = _count_hh_hl(closes, window=10)

            sector_label = row.get("meta", {}).get("sector", "") if isinstance(row.get("meta"), dict) else ""
            sector_score = sector_scores.get(sector_label, 0.0)

            change_pct = float(row.get("pChange", 0) or 0)

            trend_stock = TrendingStock(
                symbol=symbol,
                name=row.get("meta", {}).get("companyName", symbol) if isinstance(row.get("meta"), dict) else symbol,
                sector=sector_label or None,
                price=price,
                change_pct=change_pct,
                adx=adx,
                ma_20=ma20,
                ma_50=ma50,
                ma_200=ma200,
                above_ma20=above_ma20,
                above_ma50=above_ma50,
                above_ma200=above_ma200,
                rs_vs_nifty=rs,
                hh_hl_count=hh_hl,
                sector_strength_score=sector_score,
                trend_direction=TrendDirection.SIDEWAYS,  # placeholder; set after scoring
            )
            trend_stock.compute_trend_score()
            trend_stock.trend_direction = _classify_trend(
                trend_stock.trend_score,
                adx,
                above_ma20 and above_ma50 and above_ma200,
            )
            trending.append(trend_stock)

    # Filter by requested minimum direction
    direction_order = {
        TrendDirection.DOWNTREND:      0,
        TrendDirection.SIDEWAYS:       1,
        TrendDirection.UPTREND:        2,
        TrendDirection.STRONG_UPTREND: 3,
    }
    min_order = direction_order[direction]
    filtered  = [s for s in trending if direction_order[s.trend_direction] >= min_order]
    ranked    = sorted(filtered, key=lambda s: s.trend_score, reverse=True)[:top_n]

    return TrendingResult(
        stocks=ranked,
        strong_uptrends=[s for s in ranked if s.trend_direction == TrendDirection.STRONG_UPTREND],
        uptrends=[s for s in ranked if s.trend_direction == TrendDirection.UPTREND],
        nifty_50_change_pct=nifty50_change_pct,
        fetched_at=datetime.now(timezone.utc).isoformat(),
    )


def get_top_trending(result: TrendingResult, n: int = 10) -> List[TrendingStock]:
    return result.stocks[:n]


def filter_by_sector(result: TrendingResult, sector: str) -> List[TrendingStock]:
    return [s for s in result.stocks if (s.sector or "").lower() == sector.lower()]

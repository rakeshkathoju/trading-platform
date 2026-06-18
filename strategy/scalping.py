"""Scalping strategy for very short time-frame trades.

This module is intentionally stateless so it can be called from scanners,
signal services, or execution pipelines.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import List, Optional


class SignalType(str, Enum):
    BUY = "BUY"
    SELL = "SELL"
    HOLD = "HOLD"


@dataclass
class MarketTick:
    symbol: str
    price: float
    volume: int
    bid: float
    ask: float
    timestamp: str


@dataclass
class ScalpingSignal:
    symbol: str
    signal: SignalType
    confidence: float
    reason: str
    stop_loss: Optional[float] = None
    target_price: Optional[float] = None


def _ema(values: List[float], period: int) -> Optional[float]:
    if len(values) < period:
        return None
    k = 2 / (period + 1)
    ema = sum(values[:period]) / period
    for v in values[period:]:
        ema = v * k + ema * (1 - k)
    return ema


def generate_scalping_signal(
    ticks: List[MarketTick],
    max_spread_pct: float = 0.12,
    min_volume_spike: float = 1.4,
) -> ScalpingSignal:
    """Generate a fast scalping signal from recent ticks.

    Rules:
    - Spread must be tight.
    - Price above EMA(9) and EMA(9) above EMA(21) favors BUY.
    - Price below EMA(9) and EMA(9) below EMA(21) favors SELL.
    - A volume spike increases confidence.
    """
    if len(ticks) < 30:
        return ScalpingSignal(
            symbol=ticks[-1].symbol if ticks else "UNKNOWN",
            signal=SignalType.HOLD,
            confidence=0.0,
            reason="Insufficient ticks for scalping model",
        )

    symbol = ticks[-1].symbol
    prices = [t.price for t in ticks]
    volumes = [t.volume for t in ticks]
    last = ticks[-1]

    spread_pct = ((last.ask - last.bid) / last.price) * 100 if last.price > 0 else 100.0
    if spread_pct > max_spread_pct:
        return ScalpingSignal(symbol, SignalType.HOLD, 0.1, "Spread too wide")

    ema_9 = _ema(prices, 9)
    ema_21 = _ema(prices, 21)
    if ema_9 is None or ema_21 is None:
        return ScalpingSignal(symbol, SignalType.HOLD, 0.0, "EMA not available")

    avg_vol = sum(volumes[-20:]) / 20
    vol_spike = (last.volume / avg_vol) if avg_vol > 0 else 1.0

    if last.price > ema_9 > ema_21:
        confidence = 0.55 + min(max(vol_spike - 1, 0), 1.0) * 0.35
        return ScalpingSignal(
            symbol=symbol,
            signal=SignalType.BUY,
            confidence=round(min(confidence, 0.95), 4),
            reason="Micro uptrend with tight spread",
            stop_loss=round(last.price * 0.996, 4),
            target_price=round(last.price * 1.004, 4),
        )

    if last.price < ema_9 < ema_21:
        confidence = 0.55 + min(max(vol_spike - 1, 0), 1.0) * 0.35
        return ScalpingSignal(
            symbol=symbol,
            signal=SignalType.SELL,
            confidence=round(min(confidence, 0.95), 4),
            reason="Micro downtrend with tight spread",
            stop_loss=round(last.price * 1.004, 4),
            target_price=round(last.price * 0.996, 4),
        )

    return ScalpingSignal(symbol, SignalType.HOLD, 0.25, "No directional edge")

"""Swing strategy for multi-day moves using trend and pullback logic."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import List, Optional


class SignalType(str, Enum):
    BUY = "BUY"
    SELL = "SELL"
    HOLD = "HOLD"


@dataclass
class Candle:
    symbol: str
    open: float
    high: float
    low: float
    close: float
    volume: int
    timestamp: str


@dataclass
class SwingSignal:
    symbol: str
    signal: SignalType
    confidence: float
    reason: str
    stop_loss: Optional[float] = None
    target_price: Optional[float] = None


def _sma(values: List[float], period: int) -> Optional[float]:
    if len(values) < period:
        return None
    return sum(values[-period:]) / period


def _atr(candles: List[Candle], period: int = 14) -> Optional[float]:
    if len(candles) < period + 1:
        return None
    trs: List[float] = []
    for i in range(1, len(candles)):
        curr = candles[i]
        prev = candles[i - 1]
        tr = max(curr.high - curr.low, abs(curr.high - prev.close), abs(curr.low - prev.close))
        trs.append(tr)
    if len(trs) < period:
        return None
    return sum(trs[-period:]) / period


def generate_swing_signal(candles: List[Candle]) -> SwingSignal:
    if len(candles) < 60:
        return SwingSignal(
            symbol=candles[-1].symbol if candles else "UNKNOWN",
            signal=SignalType.HOLD,
            confidence=0.0,
            reason="Insufficient history for swing model",
        )

    symbol = candles[-1].symbol
    closes = [c.close for c in candles]
    last = candles[-1]

    sma_20 = _sma(closes, 20)
    sma_50 = _sma(closes, 50)
    atr = _atr(candles, 14)
    if sma_20 is None or sma_50 is None or atr is None:
        return SwingSignal(symbol, SignalType.HOLD, 0.0, "Indicators unavailable")

    bullish_trend = sma_20 > sma_50 and last.close >= sma_20
    bearish_trend = sma_20 < sma_50 and last.close <= sma_20

    if bullish_trend:
        return SwingSignal(
            symbol=symbol,
            signal=SignalType.BUY,
            confidence=0.74,
            reason="20 SMA above 50 SMA with price holding trend",
            stop_loss=round(last.close - 1.5 * atr, 4),
            target_price=round(last.close + 3.0 * atr, 4),
        )

    if bearish_trend:
        return SwingSignal(
            symbol=symbol,
            signal=SignalType.SELL,
            confidence=0.74,
            reason="20 SMA below 50 SMA with price below trend",
            stop_loss=round(last.close + 1.5 * atr, 4),
            target_price=round(last.close - 3.0 * atr, 4),
        )

    return SwingSignal(
        symbol=symbol,
        signal=SignalType.HOLD,
        confidence=0.3,
        reason="No strong swing trend alignment",
    )

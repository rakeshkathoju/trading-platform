"""Intraday strategy using VWAP and RSI-style momentum confirmation."""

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
class IntradaySignal:
    symbol: str
    signal: SignalType
    confidence: float
    reason: str
    stop_loss: Optional[float] = None
    target_price: Optional[float] = None


def _rsi(closes: List[float], period: int = 14) -> Optional[float]:
    if len(closes) < period + 1:
        return None
    gains = 0.0
    losses = 0.0
    for i in range(-period, 0):
        delta = closes[i] - closes[i - 1]
        if delta > 0:
            gains += delta
        else:
            losses -= delta
    if losses == 0:
        return 100.0
    rs = gains / losses
    return 100 - (100 / (1 + rs))


def _vwap(candles: List[Candle]) -> Optional[float]:
    if not candles:
        return None
    pv = 0.0
    vv = 0
    for c in candles:
        typical = (c.high + c.low + c.close) / 3
        pv += typical * c.volume
        vv += c.volume
    return (pv / vv) if vv > 0 else None


def generate_intraday_signal(candles: List[Candle]) -> IntradaySignal:
    if len(candles) < 20:
        return IntradaySignal(
            symbol=candles[-1].symbol if candles else "UNKNOWN",
            signal=SignalType.HOLD,
            confidence=0.0,
            reason="Insufficient candles for intraday model",
        )

    symbol = candles[-1].symbol
    closes = [c.close for c in candles]
    last = candles[-1]

    rsi = _rsi(closes, 14)
    vwap = _vwap(candles)
    if rsi is None or vwap is None:
        return IntradaySignal(symbol, SignalType.HOLD, 0.0, "Indicators unavailable")

    if last.close > vwap and 52 <= rsi <= 68:
        return IntradaySignal(
            symbol=symbol,
            signal=SignalType.BUY,
            confidence=round(min(0.55 + (rsi - 50) / 50, 0.9), 4),
            reason="Price above VWAP with constructive momentum",
            stop_loss=round(last.close * 0.992, 4),
            target_price=round(last.close * 1.012, 4),
        )

    if last.close < vwap and 32 <= rsi <= 48:
        return IntradaySignal(
            symbol=symbol,
            signal=SignalType.SELL,
            confidence=round(min(0.55 + (50 - rsi) / 50, 0.9), 4),
            reason="Price below VWAP with bearish momentum",
            stop_loss=round(last.close * 1.008, 4),
            target_price=round(last.close * 0.988, 4),
        )

    return IntradaySignal(symbol, SignalType.HOLD, 0.3, "No clean intraday setup")

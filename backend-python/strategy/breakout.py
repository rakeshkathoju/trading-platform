"""Breakout strategy for range and resistance breaks with volume confirmation."""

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
class BreakoutSignal:
    symbol: str
    signal: SignalType
    confidence: float
    breakout_level: Optional[float]
    reason: str
    stop_loss: Optional[float] = None
    target_price: Optional[float] = None


def _avg_volume(candles: List[Candle], period: int = 20) -> float:
    if len(candles) < period:
        return 0.0
    return sum(c.volume for c in candles[-period:]) / period


def _resistance(candles: List[Candle], lookback: int = 20) -> Optional[float]:
    if len(candles) < lookback:
        return None
    return max(c.high for c in candles[-lookback:])


def _support(candles: List[Candle], lookback: int = 20) -> Optional[float]:
    if len(candles) < lookback:
        return None
    return min(c.low for c in candles[-lookback:])


def generate_breakout_signal(
    candles: List[Candle],
    volume_multiplier: float = 1.8,
) -> BreakoutSignal:
    if len(candles) < 25:
        return BreakoutSignal(
            symbol=candles[-1].symbol if candles else "UNKNOWN",
            signal=SignalType.HOLD,
            confidence=0.0,
            breakout_level=None,
            reason="Insufficient candles for breakout model",
        )

    symbol = candles[-1].symbol
    last = candles[-1]
    prev = candles[-2]

    resistance = _resistance(candles[:-1], 20)
    support = _support(candles[:-1], 20)
    avg_vol = _avg_volume(candles[:-1], 20)

    if resistance is None or support is None or avg_vol <= 0:
        return BreakoutSignal(symbol, SignalType.HOLD, 0.0, None, "Range not available")

    vol_ok = last.volume >= avg_vol * volume_multiplier

    if last.close > resistance and prev.close <= resistance and vol_ok:
        confidence = 0.6 + min((last.volume / avg_vol) / 5, 0.3)
        return BreakoutSignal(
            symbol=symbol,
            signal=SignalType.BUY,
            confidence=round(min(confidence, 0.95), 4),
            breakout_level=round(resistance, 4),
            reason="Bullish breakout above resistance with volume confirmation",
            stop_loss=round(resistance * 0.992, 4),
            target_price=round(last.close + (last.close - resistance) * 2, 4),
        )

    if last.close < support and prev.close >= support and vol_ok:
        confidence = 0.6 + min((last.volume / avg_vol) / 5, 0.3)
        return BreakoutSignal(
            symbol=symbol,
            signal=SignalType.SELL,
            confidence=round(min(confidence, 0.95), 4),
            breakout_level=round(support, 4),
            reason="Bearish breakdown below support with volume confirmation",
            stop_loss=round(support * 1.008, 4),
            target_price=round(last.close - (support - last.close) * 2, 4),
        )

    return BreakoutSignal(
        symbol=symbol,
        signal=SignalType.HOLD,
        confidence=0.2,
        breakout_level=None,
        reason="No validated breakout",
    )

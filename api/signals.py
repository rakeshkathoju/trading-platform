from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from typing import List, Optional
from api.auth import get_current_user, TokenData

router = APIRouter(prefix="/signals", tags=["signals"])


class Signal(BaseModel):
    id: str
    symbol: str
    signal_type: str          # "BUY" | "SELL" | "HOLD"
    strategy: str             # e.g. "RSI_MACD_Crossover"
    confidence: float         # 0.0 – 1.0
    price_at_signal: float
    target_price: Optional[float] = None
    stop_loss: Optional[float] = None
    timeframe: str            # e.g. "15m", "1h", "1d"
    indicators: dict          # snapshot of indicator values
    notes: Optional[str] = None
    created_at: str
    expires_at: Optional[str] = None


class SignalFilter(BaseModel):
    symbol: Optional[str] = None
    signal_type: Optional[str] = None
    strategy: Optional[str] = None
    min_confidence: Optional[float] = None
    timeframe: Optional[str] = None


class SignalFeedback(BaseModel):
    signal_id: str
    outcome: str              # "WIN" | "LOSS" | "NEUTRAL"
    exit_price: float
    notes: Optional[str] = None


# Sample URL: GET /signals?symbol=RELIANCE&signal_type=BUY&strategy=rsi_macd&min_confidence=0.7&timeframe=1d&limit=50
# Sample URL: GET http://127.0.0.1:8000/signals?symbol=RELIANCE&signal_type=BUY&strategy=rsi_macd&min_confidence=0.7&timeframe=1d&limit=50
@router.get("/", response_model=List[Signal])
async def list_signals(
    symbol: Optional[str] = Query(None),
    signal_type: Optional[str] = Query(None, description="BUY, SELL, or HOLD"),
    strategy: Optional[str] = Query(None),
    min_confidence: float = Query(0.0, ge=0.0, le=1.0),
    timeframe: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=200),
    current_user: TokenData = Depends(get_current_user),
):
    # TODO: query signals from database with filters
    return []


# Sample URL: GET /signals/{signal_id}
# Sample URL: GET http://127.0.0.1:8000/signals/{signal_id}
@router.get("/{signal_id}", response_model=Signal)
async def get_signal(
    signal_id: str,
    current_user: TokenData = Depends(get_current_user),
):
    # TODO: fetch signal by id from database
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Signal not found")


# Sample URL: GET /signals/latest/RELIANCE?limit=10
# Sample URL: GET http://127.0.0.1:8000/signals/latest/RELIANCE?limit=10
@router.get("/latest/{symbol}", response_model=List[Signal])
async def get_latest_signals_for_symbol(
    symbol: str,
    limit: int = Query(10, ge=1, le=50),
    current_user: TokenData = Depends(get_current_user),
):
    # TODO: fetch latest signals for the given symbol
    return []


# Sample URL: POST /signals/{signal_id}/feedback
# Body: {"signal_id":"123","outcome":"WIN","exit_price":2345.6}
# Sample URL: POST http://127.0.0.1:8000/signals/{signal_id}/feedback
# Body: {"signal_id":"123","outcome":"WIN","exit_price":2345.6}
@router.post("/{signal_id}/feedback", status_code=status.HTTP_200_OK)
async def submit_feedback(
    signal_id: str,
    feedback: SignalFeedback,
    current_user: TokenData = Depends(get_current_user),
):
    if feedback.signal_id != signal_id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="signal_id in body does not match URL parameter",
        )
    # TODO: persist feedback for strategy evaluation
    return {"message": "Feedback recorded", "signal_id": signal_id}


# Sample URL: GET /signals/strategies/list
# Sample URL: GET http://127.0.0.1:8000/signals/strategies/list
async def list_strategies(current_user: TokenData = Depends(get_current_user)):
    # TODO: return available strategy names from strategy/ module
    strategies = [
        {"id": "rsi_macd", "name": "RSI + MACD Crossover"},
        {"id": "bb_squeeze", "name": "Bollinger Band Squeeze"},
        {"id": "vwap_reversion", "name": "VWAP Mean Reversion"},
        {"id": "momentum_breakout", "name": "Momentum Breakout"},
    ]
    return {"strategies": strategies}

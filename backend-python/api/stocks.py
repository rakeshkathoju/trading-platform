from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from typing import List, Optional
from api.auth import get_current_user, TokenData

router = APIRouter(prefix="/stocks", tags=["stocks"])


class StockQuote(BaseModel):
    symbol: str
    name: str
    price: float
    change: float
    change_pct: float
    volume: int
    market_cap: Optional[float] = None
    timestamp: str


class StockDetail(StockQuote):
    open: float
    high: float
    low: float
    prev_close: float
    week_52_high: float
    week_52_low: float
    pe_ratio: Optional[float] = None
    dividend_yield: Optional[float] = None
    avg_volume: int


class OHLCVBar(BaseModel):
    timestamp: str
    open: float
    high: float
    low: float
    close: float
    volume: int


# Sample URL: GET /stocks/quote/RELIANCE
# Sample URL: GET http://127.0.0.1:8000/stocks/quote/RELIANCE
@router.get("/quote/{symbol}", response_model=StockQuote)
async def get_quote(
    symbol: str,
    current_user: TokenData = Depends(get_current_user),
):
    # TODO: fetch live quote from market data provider
    raise HTTPException(status_code=status.HTTP_501_NOT_IMPLEMENTED, detail="Market data provider not configured")


# Sample URL: GET /stocks/detail/RELIANCE
# Sample URL: GET http://127.0.0.1:8000/stocks/detail/RELIANCE
@router.get("/detail/{symbol}", response_model=StockDetail)
async def get_detail(
    symbol: str,
    current_user: TokenData = Depends(get_current_user),
):
    # TODO: fetch detailed stock info from market data provider
    raise HTTPException(status_code=status.HTTP_501_NOT_IMPLEMENTED, detail="Market data provider not configured")


# Sample URL: GET /stocks/history/RELIANCE?interval=1d&period=1mo
# Sample URL: GET http://127.0.0.1:8000/stocks/history/RELIANCE?interval=1d&period=1mo
@router.get("/history/{symbol}", response_model=List[OHLCVBar])
async def get_history(
    symbol: str,
    interval: str = Query("1d", description="Bar interval: 1m, 5m, 15m, 1h, 1d"),
    period: str = Query("1mo", description="Lookback period: 1d, 5d, 1mo, 3mo, 6mo, 1y"),
    current_user: TokenData = Depends(get_current_user),
):
    # TODO: fetch OHLCV history from market data provider
    raise HTTPException(status_code=status.HTTP_501_NOT_IMPLEMENTED, detail="Market data provider not configured")


# Sample URL: GET /stocks/search?q=RELIANCE&limit=10
# Sample URL: GET http://127.0.0.1:8000/stocks/search?q=RELIANCE&limit=10
@router.get("/search", response_model=List[StockQuote])
async def search_stocks(
    q: str = Query(..., min_length=1, description="Ticker symbol or company name"),
    limit: int = Query(10, ge=1, le=50),
    current_user: TokenData = Depends(get_current_user),
):
    # TODO: search stocks from market data provider
    raise HTTPException(status_code=status.HTTP_501_NOT_IMPLEMENTED, detail="Market data provider not configured")


# Sample URL: GET /stocks/watchlist
# Sample URL: GET http://127.0.0.1:8000/stocks/watchlist
# Header: Authorization: Bearer <token>
@router.get("/watchlist", response_model=List[StockQuote])
async def get_watchlist(current_user: TokenData = Depends(get_current_user)):
    # TODO: load watchlist symbols from database and fetch quotes
    return []


# Sample URL: POST /stocks/watchlist/RELIANCE
# Sample URL: POST http://127.0.0.1:8000/stocks/watchlist/RELIANCE
# Header: Authorization: Bearer <token>
@router.post("/watchlist/{symbol}", status_code=status.HTTP_201_CREATED)
async def add_to_watchlist(
    symbol: str,
    current_user: TokenData = Depends(get_current_user),
):
    # TODO: persist to database
    return {"message": f"{symbol.upper()} added to watchlist"}


# Sample URL: DELETE /stocks/watchlist/RELIANCE
# Sample URL: DELETE http://127.0.0.1:8000/stocks/watchlist/RELIANCE
# Header: Authorization: Bearer <token>
@router.delete("/watchlist/{symbol}", status_code=status.HTTP_200_OK)
async def remove_from_watchlist(
    symbol: str,
    current_user: TokenData = Depends(get_current_user),
):
    # TODO: remove from database
    return {"message": f"{symbol.upper()} removed from watchlist"}

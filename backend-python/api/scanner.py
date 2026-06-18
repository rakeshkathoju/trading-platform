from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from typing import List, Optional
from api.auth import get_current_user, TokenData
from scanner.sector_strength import fetch_sector_strength
from scanner.trending_stocks import filter_by_sector, scan_trending_stocks, TrendDirection

router = APIRouter(prefix="/scanner", tags=["scanner"])


class ScanFilter(BaseModel):
    min_price: Optional[float] = None
    max_price: Optional[float] = None
    min_volume: Optional[int] = None
    min_change_pct: Optional[float] = None
    max_change_pct: Optional[float] = None
    market_cap_tier: Optional[str] = None  # "small", "mid", "large"
    sector: Optional[str] = None
    exchange: Optional[str] = None  # "NYSE", "NASDAQ", etc.


class ScanPreset(BaseModel):
    id: str
    name: str
    description: str
    filters: ScanFilter


class ScanResult(BaseModel):
    symbol: str
    name: str
    price: float
    change_pct: float
    volume: int
    relative_volume: float
    sector: Optional[str] = None
    signal: Optional[str] = None


class TrendingStockResult(BaseModel):
    symbol: str
    name: str
    sector: Optional[str] = None
    price: float
    change_pct: float
    adx: Optional[float] = None
    ma_20: Optional[float] = None
    ma_50: Optional[float] = None
    ma_200: Optional[float] = None
    above_ma20: bool
    above_ma50: bool
    above_ma200: bool
    rs_vs_nifty: Optional[float] = None
    hh_hl_count: int
    sector_strength_score: float
    trend_direction: str
    trend_score: float


class TrendingResultResponse(BaseModel):
    success: bool
    count: int
    data: List[TrendingStockResult]
    fetched_at: str


class ScanRequest(BaseModel):
    filters: ScanFilter
    limit: int = 50
    sort_by: str = "change_pct"
    sort_desc: bool = True


BUILT_IN_PRESETS = [
    ScanPreset(
        id="top_gainers",
        name="Top Gainers",
        description="Stocks with the highest % gain today",
        filters=ScanFilter(min_change_pct=2.0),
    ),
    ScanPreset(
        id="top_losers",
        name="Top Losers",
        description="Stocks with the highest % loss today",
        filters=ScanFilter(max_change_pct=-2.0),
    ),
    ScanPreset(
        id="high_volume",
        name="High Relative Volume",
        description="Stocks trading significantly above average volume",
        filters=ScanFilter(min_volume=1_000_000),
    ),
    ScanPreset(
        id="breakout",
        name="Potential Breakouts",
        description="Stocks near 52-week highs with rising volume",
        filters=ScanFilter(min_change_pct=1.0, min_volume=500_000),
    ),
]


# Sample URL: GET /scanner/presets
@router.get("/presets", response_model=List[ScanPreset])
async def list_presets(current_user: TokenData = Depends(get_current_user)):
    return BUILT_IN_PRESETS


# Sample URL: GET /scanner/presets/top_gainers
@router.get("/presets/{preset_id}", response_model=ScanPreset)
async def get_preset(
    preset_id: str,
    current_user: TokenData = Depends(get_current_user),
):
    preset = next((p for p in BUILT_IN_PRESETS if p.id == preset_id), None)
    if not preset:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Preset not found")
    return preset


# Sample URL: POST /scanner/run
# Body: {"filters":{"min_change_pct":2.0},"limit":20,"sort_by":"change_pct","sort_desc":true}
@router.post("/run", response_model=List[ScanResult])
async def run_scan(
    request: ScanRequest,
    current_user: TokenData = Depends(get_current_user),
):
    # TODO: delegate to scanner engine in scanner/ module
    raise HTTPException(status_code=status.HTTP_501_NOT_IMPLEMENTED, detail="Scanner engine not configured")


# Sample URL: POST /scanner/run/preset/top_gainers?limit=20
@router.post("/run/preset/{preset_id}", response_model=List[ScanResult])
async def run_preset_scan(
    preset_id: str,
    limit: int = Query(50, ge=1, le=200),
    current_user: TokenData = Depends(get_current_user),
):
    preset = next((p for p in BUILT_IN_PRESETS if p.id == preset_id), None)
    if not preset:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Preset not found")
    # TODO: delegate to scanner engine with preset.filters
    raise HTTPException(status_code=status.HTTP_501_NOT_IMPLEMENTED, detail="Scanner engine not configured")


# Sample URL: GET /scanner/sectors
@router.get("/sectors")
async def list_sectors(current_user: TokenData = Depends(get_current_user)):
    sectors = [
        "Technology", "Healthcare", "Financials", "Consumer Discretionary",
        "Communication Services", "Industrials", "Consumer Staples",
        "Energy", "Utilities", "Real Estate", "Materials",
    ]
    return {"sectors": sectors}


# Sample URL: GET /scanner/sector-strength?top_n=5
@router.get("/sector-strength")
async def get_sector_strength(
    top_n: int = Query(5, ge=1, le=20, description="Number of top/bottom sectors to return"),
):
    try:
        result = await fetch_sector_strength(top_n=top_n)
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"NSE data fetch failed: {exc}",
        )

    ranked = []
    for idx, s in enumerate(result.sectors, start=1):
        ranked.append(
            {
                "rank": idx,
                "sector": s.index_name,
                "change": round(s.day_change_pct, 2),
                "last": round(s.last_price, 2),
                "day_change": round(s.day_change, 2),
                "advances": s.advances,
                "declines": s.declines,
                "unchanged": s.unchanged,
                "advance_decline_ratio": (
                    round(s.advance_decline_ratio, 4)
                    if s.advance_decline_ratio is not None
                    else None
                ),
                "strength_score": round(s.strength_score, 4),
                "year_high": round(s.year_high, 2),
                "year_low": round(s.year_low, 2),
            }
        )

    if top_n < len(ranked):
        ranked = ranked[:top_n]

    return {
        "success": True,
        "count": len(ranked),
        "data": ranked,
    }


# Sample URL: GET http://127.0.0.1:8000/scanner/trending?sector=Banking&top_n=30
@router.get("/trending", response_model=TrendingResultResponse)
async def get_trending_stocks(
    universe: str = Query("nifty500", regex="^(nifty50|nifty500)$"),
    top_n: int = Query(20, ge=1, le=100),
    min_direction: TrendDirection = Query(TrendDirection.UPTREND),
    sector: Optional[str] = Query(None, description="Only include stocks from this sector"),
):
    try:
        sector_result = await fetch_sector_strength(top_n=20)
        sector_scores = {
            s.sector_label: s.strength_score
            for s in sector_result.sectors
        }
        trending = await scan_trending_stocks(
            universe=universe,
            top_n=top_n,
            direction=min_direction,
            sector_scores=sector_scores,
        )
        if sector:
            filtered = filter_by_sector(trending, sector)
            trending.stocks = filtered[:top_n]
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Trending scan failed: {exc}",
        )

    data = [
        TrendingStockResult(
            symbol=s.symbol,
            name=s.name,
            sector=s.sector,
            price=s.price,
            change_pct=s.change_pct,
            adx=s.adx,
            ma_20=s.ma_20,
            ma_50=s.ma_50,
            ma_200=s.ma_200,
            above_ma20=s.above_ma20,
            above_ma50=s.above_ma50,
            above_ma200=s.above_ma200,
            rs_vs_nifty=s.rs_vs_nifty,
            hh_hl_count=s.hh_hl_count,
            sector_strength_score=s.sector_strength_score,
            trend_direction=s.trend_direction.value,
            trend_score=s.trend_score,
        )
        for s in trending.stocks
    ]

    return {
        "success": True,
        "count": len(data),
        "data": data,
        "fetched_at": trending.fetched_at,
    }


# Sample URL: GET /scanner/trending/strong-sectors?universe=nifty500&top_n=20&top_sectors=2&min_direction=UPTREND
@router.get("/trending/strong-sectors", response_model=TrendingResultResponse)
async def get_trending_stocks_from_strong_sectors(
    universe: str = Query("nifty500", regex="^(nifty50|nifty500)$"),
    top_n: int = Query(20, ge=1, le=100),
    top_sectors: int = Query(2, ge=1, le=5, description="Number of strongest sectors to include"),
    min_direction: TrendDirection = Query(TrendDirection.UPTREND),
):
    try:
        sector_result = await fetch_sector_strength(top_n=top_sectors)
        strongest_sectors = [s.sector_label for s in sector_result.strongest[:top_sectors]]
        sector_scores = {
            s.sector_label: s.strength_score
            for s in sector_result.sectors
        }

        trending = await scan_trending_stocks(
            universe=universe,
            top_n=top_n * 3,
            direction=min_direction,
            sector_scores=sector_scores,
        )

        filtered = [
            s for s in trending.stocks
            if s.sector and s.sector.lower() in {label.lower() for label in strongest_sectors}
        ]
        filtered = filtered[:top_n]
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=f"Trending scan failed: {exc}",
        )

    data = [
        TrendingStockResult(
            symbol=s.symbol,
            name=s.name,
            sector=s.sector,
            price=s.price,
            change_pct=s.change_pct,
            adx=s.adx,
            ma_20=s.ma_20,
            ma_50=s.ma_50,
            ma_200=s.ma_200,
            above_ma20=s.above_ma20,
            above_ma50=s.above_ma50,
            above_ma200=s.above_ma200,
            rs_vs_nifty=s.rs_vs_nifty,
            hh_hl_count=s.hh_hl_count,
            sector_strength_score=s.sector_strength_score,
            trend_direction=s.trend_direction.value,
            trend_score=s.trend_score,
        )
        for s in filtered
    ]

    return {
        "success": True,
        "count": len(data),
        "data": data,
        "fetched_at": trending.fetched_at,
    }

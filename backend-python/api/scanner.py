from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel
from typing import List, Optional
from api.auth import get_current_user, TokenData
from scanner.sector_strength import fetch_sector_strength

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


@router.get("/presets", response_model=List[ScanPreset])
async def list_presets(current_user: TokenData = Depends(get_current_user)):
    return BUILT_IN_PRESETS


@router.get("/presets/{preset_id}", response_model=ScanPreset)
async def get_preset(
    preset_id: str,
    current_user: TokenData = Depends(get_current_user),
):
    preset = next((p for p in BUILT_IN_PRESETS if p.id == preset_id), None)
    if not preset:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Preset not found")
    return preset


@router.post("/run", response_model=List[ScanResult])
async def run_scan(
    request: ScanRequest,
    current_user: TokenData = Depends(get_current_user),
):
    # TODO: delegate to scanner engine in scanner/ module
    raise HTTPException(status_code=status.HTTP_501_NOT_IMPLEMENTED, detail="Scanner engine not configured")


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


@router.get("/sectors")
async def list_sectors(current_user: TokenData = Depends(get_current_user)):
    sectors = [
        "Technology", "Healthcare", "Financials", "Consumer Discretionary",
        "Communication Services", "Industrials", "Consumer Staples",
        "Energy", "Utilities", "Real Estate", "Materials",
    ]
    return {"sectors": sectors}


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

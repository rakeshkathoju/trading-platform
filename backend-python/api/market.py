from fastapi import APIRouter, HTTPException, Query, status
from execution.breeze import BreezeClient

router = APIRouter(prefix="/market", tags=["market"])

# Shared singleton — reads BREEZE_API_KEY, BREEZE_SECRET_KEY, BREEZE_SESSION from .env
_breeze = BreezeClient.from_env()


@router.get("/quotes")
def get_market_quotes(
    symbol: str = Query(..., description="NSE ticker symbol e.g. RELIANCE"),
    exchange: str = Query("NSE", description="NSE | BSE | NFO | MCX"),
    product_type: str = Query("cash", description="cash | futures | options"),
):
    result = _breeze.get_quotes(
        stock_code=symbol.upper(),
        exchange_code=exchange.upper(),
        product_type=product_type.lower(),
    )

    if not result["success"]:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=result["error"],
        )

    return result["data"]

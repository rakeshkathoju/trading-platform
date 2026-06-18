from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, validator
from typing import List, Optional
from api.auth import get_current_user, TokenData

router = APIRouter(prefix="/orders", tags=["orders"])


class OrderCreate(BaseModel):
    symbol: str
    side: str                   # "BUY" | "SELL"
    order_type: str             # "MARKET" | "LIMIT" | "STOP" | "STOP_LIMIT"
    quantity: float
    limit_price: Optional[float] = None
    stop_price: Optional[float] = None
    time_in_force: str = "DAY"  # "DAY" | "GTC" | "IOC" | "FOK"
    notes: Optional[str] = None

    @validator("side")
    def validate_side(cls, v):
        if v.upper() not in {"BUY", "SELL"}:
            raise ValueError("side must be BUY or SELL")
        return v.upper()

    @validator("order_type")
    def validate_order_type(cls, v):
        allowed = {"MARKET", "LIMIT", "STOP", "STOP_LIMIT"}
        if v.upper() not in allowed:
            raise ValueError(f"order_type must be one of {allowed}")
        return v.upper()

    @validator("limit_price", always=True)
    def limit_price_required_for_limit(cls, v, values):
        order_type = values.get("order_type", "")
        if order_type in {"LIMIT", "STOP_LIMIT"} and v is None:
            raise ValueError("limit_price is required for LIMIT and STOP_LIMIT orders")
        return v

    @validator("stop_price", always=True)
    def stop_price_required_for_stop(cls, v, values):
        order_type = values.get("order_type", "")
        if order_type in {"STOP", "STOP_LIMIT"} and v is None:
            raise ValueError("stop_price is required for STOP and STOP_LIMIT orders")
        return v


class Order(BaseModel):
    id: str
    symbol: str
    side: str
    order_type: str
    quantity: float
    filled_quantity: float
    limit_price: Optional[float]
    stop_price: Optional[float]
    avg_fill_price: Optional[float]
    status: str         # "PENDING" | "OPEN" | "FILLED" | "PARTIALLY_FILLED" | "CANCELLED" | "REJECTED"
    time_in_force: str
    notes: Optional[str]
    created_at: str
    updated_at: str


class OrderModify(BaseModel):
    quantity: Optional[float] = None
    limit_price: Optional[float] = None
    stop_price: Optional[float] = None
    time_in_force: Optional[str] = None


# Sample URL: POST http://127.0.0.1:8000/orders/
# Body: {"symbol":"RELIANCE","side":"BUY","order_type":"MARKET","quantity":10}
@router.post("/", response_model=Order, status_code=status.HTTP_201_CREATED)
async def place_order(
    order: OrderCreate,
    current_user: TokenData = Depends(get_current_user),
):
    # TODO: route to execution engine in execution/ module
    raise HTTPException(status_code=status.HTTP_501_NOT_IMPLEMENTED, detail="Execution engine not configured")


# Sample URL: GET http://127.0.0.1:8000/orders?symbol=RELIANCE&status=OPEN&side=BUY&limit=50
@router.get("/", response_model=List[Order])
async def list_orders(
    symbol: Optional[str] = Query(None),
    order_status: Optional[str] = Query(None, alias="status"),
    side: Optional[str] = Query(None),
    limit: int = Query(50, ge=1, le=200),
    current_user: TokenData = Depends(get_current_user),
):
    # TODO: query orders from database
    return []


# Sample URL: GET http://127.0.0.1:8000/orders/open
@router.get("/open", response_model=List[Order])
async def list_open_orders(current_user: TokenData = Depends(get_current_user)):
    # TODO: fetch open/pending orders from database
    return []


# Sample URL: GET http://127.0.0.1:8000/orders/{order_id}
@router.get("/{order_id}", response_model=Order)
async def get_order(
    order_id: str,
    current_user: TokenData = Depends(get_current_user),
):
    # TODO: fetch order by id from database
    raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Order not found")


# Sample URL: PATCH http://127.0.0.1:8000/orders/{order_id}
# Body: {"quantity":20, "limit_price":2500}
@router.patch("/{order_id}", response_model=Order)
async def modify_order(
    order_id: str,
    changes: OrderModify,
    current_user: TokenData = Depends(get_current_user),
):
    # TODO: validate order is still modifiable, then update via execution engine
    raise HTTPException(status_code=status.HTTP_501_NOT_IMPLEMENTED, detail="Execution engine not configured")


# Sample URL: DELETE http://127.0.0.1:8000/orders/{order_id}
@router.delete("/{order_id}", status_code=status.HTTP_200_OK)
async def cancel_order(
    order_id: str,
    current_user: TokenData = Depends(get_current_user),
):
    # TODO: send cancel request to execution engine
    raise HTTPException(status_code=status.HTTP_501_NOT_IMPLEMENTED, detail="Execution engine not configured")


# Sample URL: GET http://127.0.0.1:8000/orders/history/trades?symbol=RELIANCE&limit=100
@router.get("/history/trades", response_model=List[Order])
async def get_trade_history(
    symbol: Optional[str] = Query(None),
    limit: int = Query(100, ge=1, le=500),
    current_user: TokenData = Depends(get_current_user),
):
    # TODO: return filled orders from database
    return []

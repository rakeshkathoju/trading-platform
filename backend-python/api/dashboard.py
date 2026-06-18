from fastapi import APIRouter, Depends, Query
from pydantic import BaseModel
from typing import List, Optional
from api.auth import get_current_user, TokenData

router = APIRouter(prefix="/dashboard", tags=["dashboard"])


class PortfolioSummary(BaseModel):
    total_value: float
    cash_balance: float
    invested_value: float
    day_pnl: float
    day_pnl_pct: float
    total_pnl: float
    total_pnl_pct: float
    open_positions: int
    open_orders: int


class Position(BaseModel):
    symbol: str
    name: str
    quantity: float
    avg_cost: float
    current_price: float
    market_value: float
    unrealized_pnl: float
    unrealized_pnl_pct: float
    day_pnl: float
    weight_pct: float


class RecentTrade(BaseModel):
    id: str
    symbol: str
    side: str
    quantity: float
    fill_price: float
    pnl: Optional[float]
    executed_at: str


class AlertSummary(BaseModel):
    id: str
    symbol: str
    alert_type: str
    message: str
    triggered_at: str
    acknowledged: bool


class PerformanceMetrics(BaseModel):
    period: str
    total_return_pct: float
    sharpe_ratio: Optional[float]
    max_drawdown_pct: Optional[float]
    win_rate: Optional[float]
    avg_win_pct: Optional[float]
    avg_loss_pct: Optional[float]
    total_trades: int


class DashboardOverview(BaseModel):
    portfolio: PortfolioSummary
    positions: List[Position]
    recent_trades: List[RecentTrade]
    recent_alerts: List[AlertSummary]
    performance: PerformanceMetrics


# Sample URL: GET http://127.0.0.1:8000/dashboard/overview
# Header: Authorization: Bearer <token>
@router.get("/overview", response_model=DashboardOverview)
async def get_overview(current_user: TokenData = Depends(get_current_user)):
    # TODO: aggregate data from portfolio, orders, alerts, and analytics modules
    return DashboardOverview(
        portfolio=PortfolioSummary(
            total_value=0.0,
            cash_balance=0.0,
            invested_value=0.0,
            day_pnl=0.0,
            day_pnl_pct=0.0,
            total_pnl=0.0,
            total_pnl_pct=0.0,
            open_positions=0,
            open_orders=0,
        ),
        positions=[],
        recent_trades=[],
        recent_alerts=[],
        performance=PerformanceMetrics(
            period="1mo",
            total_return_pct=0.0,
            sharpe_ratio=None,
            max_drawdown_pct=None,
            win_rate=None,
            avg_win_pct=None,
            avg_loss_pct=None,
            total_trades=0,
        ),
    )


# Sample URL: GET http://127.0.0.1:8000/dashboard/portfolio
# Header: Authorization: Bearer <token>
@router.get("/portfolio", response_model=PortfolioSummary)
async def get_portfolio_summary(current_user: TokenData = Depends(get_current_user)):
    # TODO: compute from positions and account balance
    return PortfolioSummary(
        total_value=0.0,
        cash_balance=0.0,
        invested_value=0.0,
        day_pnl=0.0,
        day_pnl_pct=0.0,
        total_pnl=0.0,
        total_pnl_pct=0.0,
        open_positions=0,
        open_orders=0,
    )


# Sample URL: GET http://127.0.0.1:8000/dashboard/positions
# Header: Authorization: Bearer <token>
@router.get("/positions", response_model=List[Position])
async def get_positions(current_user: TokenData = Depends(get_current_user)):
    # TODO: load open positions from database and enrich with live prices
    return []


# Sample URL: GET http://127.0.0.1:8000/dashboard/performance?period=1mo
# Header: Authorization: Bearer <token>
@router.get("/performance", response_model=PerformanceMetrics)
async def get_performance(
    period: str = Query("1mo", description="Performance period: 1d, 1w, 1mo, 3mo, 6mo, 1y, all"),
    current_user: TokenData = Depends(get_current_user),
):
    # TODO: calculate performance metrics from trade history
    return PerformanceMetrics(
        period=period,
        total_return_pct=0.0,
        sharpe_ratio=None,
        max_drawdown_pct=None,
        win_rate=None,
        avg_win_pct=None,
        avg_loss_pct=None,
        total_trades=0,
    )


# Sample URL: GET http://127.0.0.1:8000/dashboard/alerts/recent?limit=20&unacknowledged_only=false
# Header: Authorization: Bearer <token>
@router.get("/alerts/recent", response_model=List[AlertSummary])
async def get_recent_alerts(
    limit: int = Query(20, ge=1, le=100),
    unacknowledged_only: bool = Query(False),
    current_user: TokenData = Depends(get_current_user),
):
    # TODO: fetch recent alerts from database
    return []


# Sample URL: POST http://127.0.0.1:8000/dashboard/alerts/{alert_id}/acknowledge
# Header: Authorization: Bearer <token>
@router.post("/alerts/{alert_id}/acknowledge")
async def acknowledge_alert(
    alert_id: str,
    current_user: TokenData = Depends(get_current_user),
):
    # TODO: mark alert as acknowledged in database
    return {"message": "Alert acknowledged", "alert_id": alert_id}

from api.market import router as market_router
from api.auth import router as auth_router
from api.stocks import router as stocks_router
from api.scanner import router as scanner_router
from api.signals import router as signals_router
from api.orders import router as orders_router
from api.dashboard import router as dashboard_router

__all__ = [
    "market_router",
    "auth_router",
    "stocks_router",
    "scanner_router",
    "signals_router",
    "orders_router",
    "dashboard_router",
]

from fastapi import FastAPI
from api import (
    market_router,
    auth_router,
    stocks_router,
    scanner_router,
    signals_router,
    orders_router,
    dashboard_router,
)

app = FastAPI(title="Trading Platform API")

app.include_router(market_router)
app.include_router(auth_router)
app.include_router(stocks_router)
app.include_router(scanner_router)
app.include_router(signals_router)
app.include_router(orders_router)
app.include_router(dashboard_router)


# http://127.0.0.1:8000/
# http://127.0.0.1:8000/market/quotes?symbol=CDSL
# 
# 
@app.get("/")
def home():
    return {"message": "Trading Platform Running"}

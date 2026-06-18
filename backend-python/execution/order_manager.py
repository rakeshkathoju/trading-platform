"""Order manager that routes to Breeze and enforces risk constraints."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Dict, Optional

from execution.breeze import BreezeClient
from execution.risk_manager import AccountState, RiskCheckResult, RiskManager


@dataclass
class ExecutionOrder:
    symbol: str
    side: str                    # BUY | SELL
    quantity: int
    order_type: str              # market | limit | stoploss
    exchange_code: str = "NSE"
    product: str = "cash"
    price: Optional[float] = None
    stoploss: Optional[float] = None
    validity: str = "day"


@dataclass
class OrderManagerResult:
    success: bool
    message: str
    risk: Optional[RiskCheckResult] = None
    broker_response: Optional[Dict[str, Any]] = None


@dataclass
class OrderManager:
    breeze: BreezeClient
    risk_manager: RiskManager = field(default_factory=RiskManager)
    account_state: Optional[AccountState] = None

    def update_account_state(self, state: AccountState) -> None:
        self.account_state = state

    def _ensure_state(self) -> AccountState:
        if self.account_state is None:
            # Safe default; caller should update with live account values.
            self.account_state = AccountState(
                current_equity=0.0,
                start_of_day_equity=0.0,
                realised_pnl_day=0.0,
                open_risk_amount=0.0,
            )
        return self.account_state

    def _order_notional(self, order: ExecutionOrder) -> float:
        reference_price = order.price if order.price is not None else 0.0
        return max(0.0, reference_price * order.quantity)

    def _stop_loss_pct(self, order: ExecutionOrder) -> float:
        if order.price is None or order.stoploss is None or order.price <= 0:
            return 0.01
        return abs(order.price - order.stoploss) / order.price

    def place_order(self, order: ExecutionOrder) -> OrderManagerResult:
        state = self._ensure_state()
        notional = self._order_notional(order)
        stop_loss_pct = self._stop_loss_pct(order)

        risk = self.risk_manager.validate_order_risk(
            state=state,
            order_notional=notional,
            stop_loss_pct=stop_loss_pct,
        )
        if not risk.allowed:
            return OrderManagerResult(
                success=False,
                message=risk.reason,
                risk=risk,
                broker_response=None,
            )

        broker = self.breeze.place_order(
            stock_code=order.symbol,
            exchange_code=order.exchange_code,
            product=order.product,
            action=order.side.lower(),
            order_type=order.order_type.lower(),
            quantity=order.quantity,
            price=order.price,
            stoploss=order.stoploss,
            validity=order.validity,
        )

        return OrderManagerResult(
            success=bool(broker.get("success")),
            message="Order placed" if broker.get("success") else str(broker.get("error")),
            risk=risk,
            broker_response=broker,
        )

    def modify_order(
        self,
        order_id: str,
        exchange_code: str = "NSE",
        order_type: Optional[str] = None,
        quantity: Optional[int] = None,
        price: Optional[float] = None,
        stoploss: Optional[float] = None,
        validity: Optional[str] = None,
    ) -> OrderManagerResult:
        broker = self.breeze.modify_order(
            order_id=order_id,
            exchange_code=exchange_code,
            order_type=order_type,
            quantity=quantity,
            price=price,
            stoploss=stoploss,
            validity=validity,
        )

        return OrderManagerResult(
            success=bool(broker.get("success")),
            message="Order modified" if broker.get("success") else str(broker.get("error")),
            risk=None,
            broker_response=broker,
        )

    def cancel_order(self, order_id: str, exchange_code: str = "NSE") -> OrderManagerResult:
        broker = self.breeze.cancel_order(order_id=order_id, exchange_code=exchange_code)

        return OrderManagerResult(
            success=bool(broker.get("success")),
            message="Order canceled" if broker.get("success") else str(broker.get("error")),
            risk=None,
            broker_response=broker,
        )

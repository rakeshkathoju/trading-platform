"""Risk management rules for order approvals.

Hard limits:
- Max loss per trade: 1% of current equity
- Daily drawdown: 3% from start-of-day equity
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Optional


@dataclass
class RiskLimits:
    max_loss_pct: float = 0.01          # 1%
    daily_drawdown_pct: float = 0.03    # 3%


@dataclass
class AccountState:
    current_equity: float
    start_of_day_equity: float
    realised_pnl_day: float = 0.0
    open_risk_amount: float = 0.0


@dataclass
class RiskCheckResult:
    allowed: bool
    reason: str
    max_loss_amount: float
    drawdown_amount: float
    drawdown_pct: float


class RiskManager:
    def __init__(self, limits: Optional[RiskLimits] = None) -> None:
        self.limits = limits or RiskLimits()

    def max_loss_amount(self, equity: float) -> float:
        return max(0.0, equity * self.limits.max_loss_pct)

    def daily_drawdown_amount(self, start_of_day_equity: float) -> float:
        return max(0.0, start_of_day_equity * self.limits.daily_drawdown_pct)

    def current_drawdown_amount(self, state: AccountState) -> float:
        return max(0.0, state.start_of_day_equity - state.current_equity)

    def current_drawdown_pct(self, state: AccountState) -> float:
        if state.start_of_day_equity <= 0:
            return 0.0
        return self.current_drawdown_amount(state) / state.start_of_day_equity

    def can_trade_today(self, state: AccountState) -> RiskCheckResult:
        drawdown_amount = self.current_drawdown_amount(state)
        drawdown_pct = self.current_drawdown_pct(state)
        max_dd_amount = self.daily_drawdown_amount(state.start_of_day_equity)

        if drawdown_amount >= max_dd_amount:
            return RiskCheckResult(
                allowed=False,
                reason="Daily drawdown limit breached (>= 3%)",
                max_loss_amount=self.max_loss_amount(state.current_equity),
                drawdown_amount=drawdown_amount,
                drawdown_pct=round(drawdown_pct, 6),
            )

        return RiskCheckResult(
            allowed=True,
            reason="Daily risk checks passed",
            max_loss_amount=self.max_loss_amount(state.current_equity),
            drawdown_amount=drawdown_amount,
            drawdown_pct=round(drawdown_pct, 6),
        )

    def validate_order_risk(
        self,
        state: AccountState,
        order_notional: float,
        stop_loss_pct: float,
    ) -> RiskCheckResult:
        day_check = self.can_trade_today(state)
        if not day_check.allowed:
            return day_check

        if order_notional <= 0:
            return RiskCheckResult(
                allowed=False,
                reason="Order notional must be positive",
                max_loss_amount=self.max_loss_amount(state.current_equity),
                drawdown_amount=day_check.drawdown_amount,
                drawdown_pct=day_check.drawdown_pct,
            )

        if stop_loss_pct <= 0:
            return RiskCheckResult(
                allowed=False,
                reason="stop_loss_pct must be positive",
                max_loss_amount=self.max_loss_amount(state.current_equity),
                drawdown_amount=day_check.drawdown_amount,
                drawdown_pct=day_check.drawdown_pct,
            )

        projected_trade_loss = order_notional * stop_loss_pct
        max_allowed_loss = self.max_loss_amount(state.current_equity)

        if projected_trade_loss > max_allowed_loss:
            return RiskCheckResult(
                allowed=False,
                reason=(
                    "Order rejected: projected max loss exceeds 1% cap "
                    f"({projected_trade_loss:.2f} > {max_allowed_loss:.2f})"
                ),
                max_loss_amount=max_allowed_loss,
                drawdown_amount=day_check.drawdown_amount,
                drawdown_pct=day_check.drawdown_pct,
            )

        return RiskCheckResult(
            allowed=True,
            reason="Order risk within limits",
            max_loss_amount=max_allowed_loss,
            drawdown_amount=day_check.drawdown_amount,
            drawdown_pct=day_check.drawdown_pct,
        )

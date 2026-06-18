"""Telegram alert sender for trade signals."""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Optional

import requests


@dataclass
class TradeAlert:
    side: str
    symbol: str
    entry: float
    stop_loss: float
    target: float
    notes: Optional[str] = None


class TelegramAlerter:
    def __init__(
        self,
        bot_token: Optional[str] = None,
        chat_id: Optional[str] = None,
    ) -> None:
        self.bot_token = bot_token or os.getenv("TELEGRAM_BOT_TOKEN", "")
        self.chat_id = chat_id or os.getenv("TELEGRAM_CHAT_ID", "")

    def is_configured(self) -> bool:
        return bool(self.bot_token and self.chat_id)

    def format_trade_alert(self, alert: TradeAlert) -> str:
        side = alert.side.upper()
        symbol = alert.symbol.upper()

        lines = [
            f"{side} {symbol}",
            f"Entry: {alert.entry}",
            f"SL: {alert.stop_loss}",
            f"Target: {alert.target}",
        ]
        if alert.notes:
            lines.append(f"Notes: {alert.notes}")
        return "\n".join(lines)

    def send_text(self, message: str, parse_mode: Optional[str] = None) -> dict:
        if not self.is_configured():
            return {
                "success": False,
                "error": "Telegram is not configured. Set TELEGRAM_BOT_TOKEN and TELEGRAM_CHAT_ID.",
                "data": None,
            }

        url = f"https://api.telegram.org/bot{self.bot_token}/sendMessage"
        payload = {
            "chat_id": self.chat_id,
            "text": message,
        }
        if parse_mode:
            payload["parse_mode"] = parse_mode

        try:
            response = requests.post(url, json=payload, timeout=15)
            response.raise_for_status()
            data = response.json()
            return {"success": True, "error": None, "data": data}
        except Exception as exc:
            return {"success": False, "error": f"Telegram send failed: {exc}", "data": None}

    def send_trade_alert(self, alert: TradeAlert) -> dict:
        message = self.format_trade_alert(alert)
        return self.send_text(message)


if __name__ == "__main__":
    alerter = TelegramAlerter()
    sample = TradeAlert(side="BUY", symbol="RELIANCE", entry=1500, stop_loss=1490, target=1520)
    print(alerter.format_trade_alert(sample))

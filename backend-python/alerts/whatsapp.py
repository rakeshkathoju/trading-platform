"""WhatsApp alert sender for trade signals.

Default integration uses Twilio WhatsApp API.
Required environment variables:
- TWILIO_ACCOUNT_SID
- TWILIO_AUTH_TOKEN
- TWILIO_WHATSAPP_FROM (example: whatsapp:+14155238886)
- TWILIO_WHATSAPP_TO   (example: whatsapp:+919999999999)
"""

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


class WhatsAppAlerter:
    def __init__(
        self,
        account_sid: Optional[str] = None,
        auth_token: Optional[str] = None,
        from_number: Optional[str] = None,
        to_number: Optional[str] = None,
    ) -> None:
        self.account_sid = account_sid or os.getenv("TWILIO_ACCOUNT_SID", "")
        self.auth_token = auth_token or os.getenv("TWILIO_AUTH_TOKEN", "")
        self.from_number = from_number or os.getenv("TWILIO_WHATSAPP_FROM", "")
        self.to_number = to_number or os.getenv("TWILIO_WHATSAPP_TO", "")

    def is_configured(self) -> bool:
        return bool(self.account_sid and self.auth_token and self.from_number and self.to_number)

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

    def send_text(self, message: str) -> dict:
        if not self.is_configured():
            return {
                "success": False,
                "error": (
                    "WhatsApp is not configured. Set TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN, "
                    "TWILIO_WHATSAPP_FROM and TWILIO_WHATSAPP_TO."
                ),
                "data": None,
            }

        url = f"https://api.twilio.com/2010-04-01/Accounts/{self.account_sid}/Messages.json"
        payload = {
            "From": self.from_number,
            "To": self.to_number,
            "Body": message,
        }

        try:
            response = requests.post(
                url,
                data=payload,
                auth=(self.account_sid, self.auth_token),
                timeout=20,
            )
            response.raise_for_status()
            data = response.json()
            return {"success": True, "error": None, "data": data}
        except Exception as exc:
            return {"success": False, "error": f"WhatsApp send failed: {exc}", "data": None}

    def send_trade_alert(self, alert: TradeAlert) -> dict:
        message = self.format_trade_alert(alert)
        return self.send_text(message)


if __name__ == "__main__":
    alerter = WhatsAppAlerter()
    sample = TradeAlert(side="BUY", symbol="RELIANCE", entry=1500, stop_loss=1490, target=1520)
    print(alerter.format_trade_alert(sample))

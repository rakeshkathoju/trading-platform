"""Breeze Connect wrapper.

Provides a stable interface for:
- place_order()
- modify_order()
- cancel_order()

If `breeze_connect` is unavailable, methods return a structured error
instead of raising import-time failures.
"""

from __future__ import annotations

import os
from dataclasses import dataclass
from typing import Any, Dict, Optional

from dotenv import load_dotenv


load_dotenv()


@dataclass
class BreezeConfig:
    api_key: str
    api_secret: str
    session_token: str


class BreezeClient:
    def __init__(self, config: BreezeConfig) -> None:
        self.config = config
        self._client = None
        self._init_error: Optional[str] = None
        if not self.config.api_key or not self.config.api_secret or not self.config.session_token:
            self._init_error = (
                "Missing Breeze credentials. Set BREEZE_API_KEY, BREEZE_SECRET_KEY, and BREEZE_SESSION in environment/.env"
            )
            return
        self._initialize_client()

    @classmethod
    def from_env(cls) -> "BreezeClient":
        """Create a Breeze client from environment variables.

        Expected variables:
        - BREEZE_API_KEY
        - BREEZE_SECRET_KEY
        - BREEZE_SESSION
        """
        config = BreezeConfig(
            api_key=os.getenv("BREEZE_API_KEY", ""),
            api_secret=os.getenv("BREEZE_SECRET_KEY", ""),
            session_token=os.getenv("BREEZE_SESSION", ""),
        )
        return cls(config)

    def _initialize_client(self) -> None:
        try:
            from breeze_connect import BreezeConnect
        except Exception as exc:
            self._init_error = f"breeze_connect import failed: {exc}"
            return

        try:
            client = BreezeConnect(api_key=self.config.api_key)
            client.generate_session(
                api_secret=self.config.api_secret,
                session_token=self.config.session_token,
            )
            self._client = client
        except Exception as exc:
            self._init_error = f"Breeze session initialization failed: {exc}"

    def _not_ready_response(self) -> Dict[str, Any]:
        return {
            "success": False,
            "error": self._init_error or "Breeze client not initialized",
            "data": None,
        }

    def place_order(
        self,
        stock_code: str,
        exchange_code: str,
        product: str,
        action: str,
        order_type: str,
        quantity: int,
        price: Optional[float] = None,
        stoploss: Optional[float] = None,
        validity: str = "day",
    ) -> Dict[str, Any]:
        if self._client is None:
            return self._not_ready_response()

        try:
            payload = {
                "stock_code": stock_code,
                "exchange_code": exchange_code,
                "product": product,
                "action": action,
                "order_type": order_type,
                "quantity": quantity,
                "validity": validity,
            }
            if price is not None:
                payload["price"] = str(price)
            if stoploss is not None:
                payload["stoploss"] = str(stoploss)

            data = self._client.place_order(**payload)
            return {"success": True, "error": None, "data": data}
        except Exception as exc:
            return {"success": False, "error": f"place_order failed: {exc}", "data": None}

    def modify_order(
        self,
        order_id: str,
        exchange_code: str,
        order_type: Optional[str] = None,
        quantity: Optional[int] = None,
        price: Optional[float] = None,
        stoploss: Optional[float] = None,
        validity: Optional[str] = None,
    ) -> Dict[str, Any]:
        if self._client is None:
            return self._not_ready_response()

        try:
            payload: Dict[str, Any] = {
                "order_id": order_id,
                "exchange_code": exchange_code,
            }
            if order_type is not None:
                payload["order_type"] = order_type
            if quantity is not None:
                payload["quantity"] = quantity
            if price is not None:
                payload["price"] = str(price)
            if stoploss is not None:
                payload["stoploss"] = str(stoploss)
            if validity is not None:
                payload["validity"] = validity

            data = self._client.modify_order(**payload)
            return {"success": True, "error": None, "data": data}
        except Exception as exc:
            return {"success": False, "error": f"modify_order failed: {exc}", "data": None}

    def cancel_order(self, order_id: str, exchange_code: str) -> Dict[str, Any]:
        if self._client is None:
            return self._not_ready_response()

        try:
            data = self._client.cancel_order(order_id=order_id, exchange_code=exchange_code)
            return {"success": True, "error": None, "data": data}
        except Exception as exc:
            return {"success": False, "error": f"cancel_order failed: {exc}", "data": None}

    def get_quotes(
        self,
        stock_code: str,
        exchange_code: str = "NSE",
        product_type: str = "cash",
        expiry_date: str = "",
        right: str = "others",
        strike_price: str = "0",
    ) -> Dict[str, Any]:
        """Fetch live market quote for a stock from Breeze.

        Args:
            stock_code    : NSE ticker symbol e.g. "RELIANCE"
            exchange_code : "NSE" | "BSE" | "NFO" | "MCX"
            product_type  : "cash" | "futures" | "options"
            expiry_date   : required for futures/options e.g. "2024-12-26T06:00:00.000Z"
            right         : "call" | "put" | "others" (for options)
            strike_price  : required for options e.g. "2500"
        """
        if self._client is None:
            return self._not_ready_response()

        try:
            data = self._client.get_quotes(
                stock_code=stock_code,
                exchange_code=exchange_code,
                product_type=product_type,
                expiry_date=expiry_date,
                right=right,
                strike_price=strike_price,
            )
            return {"success": True, "error": None, "data": data}
        except Exception as exc:
            return {"success": False, "error": f"get_quotes failed: {exc}", "data": None}

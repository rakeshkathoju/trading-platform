"""LLM analysis utilities for trading decisions.

Supports:
- OpenAI GPT models via official OpenAI Python SDK
- Local LLMs via OpenAI-compatible endpoints (LM Studio / vLLM / llama.cpp server)
- Ollama local inference endpoint
"""

from __future__ import annotations

import json
import os
from dataclasses import dataclass
from typing import Any, Dict, Optional

import httpx


@dataclass
class LLMDecision:
    symbol: str
    action: str
    confidence: float
    rationale: str
    risks: list[str]
    raw_text: str


class LLMAnalyzer:
    """Unified LLM interface for cloud and local model backends."""

    def __init__(
        self,
        openai_model: str = "gpt-4o-mini",
        local_model: str = "llama3.1:8b",
        openai_base_url: Optional[str] = None,
    ) -> None:
        self.openai_model = openai_model
        self.local_model = local_model
        self.openai_base_url = openai_base_url

    def _build_prompt(self, symbol: str, market_context: Dict[str, Any]) -> str:
        return (
            "You are a disciplined quantitative trading assistant.\n"
            "Given the market context, return ONLY JSON with keys: "
            "action (BUY/SELL/HOLD), confidence (0-1), rationale, risks (array).\n"
            f"Symbol: {symbol}\n"
            f"MarketContext: {json.dumps(market_context, ensure_ascii=True)}"
        )

    def _parse_json_response(self, symbol: str, text: str) -> LLMDecision:
        action = "HOLD"
        confidence = 0.0
        rationale = "Model response could not be parsed"
        risks: list[str] = ["Unparsed response"]

        try:
            payload = json.loads(text)
            action = str(payload.get("action", "HOLD")).upper()
            if action not in {"BUY", "SELL", "HOLD"}:
                action = "HOLD"
            confidence = float(payload.get("confidence", 0.0))
            confidence = min(max(confidence, 0.0), 1.0)
            rationale = str(payload.get("rationale", "No rationale provided"))
            parsed_risks = payload.get("risks", [])
            if isinstance(parsed_risks, list):
                risks = [str(r) for r in parsed_risks]
        except Exception:
            pass

        return LLMDecision(
            symbol=symbol,
            action=action,
            confidence=round(confidence, 4),
            rationale=rationale,
            risks=risks,
            raw_text=text,
        )

    def analyze_with_openai(self, symbol: str, market_context: Dict[str, Any]) -> LLMDecision:
        """Use OpenAI GPT models. Requires OPENAI_API_KEY."""
        try:
            from openai import OpenAI
        except Exception as exc:
            return LLMDecision(
                symbol=symbol,
                action="HOLD",
                confidence=0.0,
                rationale=f"OpenAI SDK not available: {exc}",
                risks=["Missing dependency: openai"],
                raw_text="",
            )

        api_key = os.getenv("OPENAI_API_KEY")
        if not api_key:
            return LLMDecision(
                symbol=symbol,
                action="HOLD",
                confidence=0.0,
                rationale="OPENAI_API_KEY is not configured",
                risks=["Missing API key"],
                raw_text="",
            )

        client = OpenAI(api_key=api_key, base_url=self.openai_base_url)
        prompt = self._build_prompt(symbol, market_context)

        try:
            response = client.chat.completions.create(
                model=self.openai_model,
                temperature=0.2,
                messages=[
                    {"role": "system", "content": "Respond with valid JSON only."},
                    {"role": "user", "content": prompt},
                ],
            )
            text = response.choices[0].message.content or "{}"
            return self._parse_json_response(symbol, text)
        except Exception as exc:
            return LLMDecision(
                symbol=symbol,
                action="HOLD",
                confidence=0.0,
                rationale=f"OpenAI call failed: {exc}",
                risks=["LLM call failure"],
                raw_text="",
            )

    def analyze_with_local_openai_compatible(
        self,
        symbol: str,
        market_context: Dict[str, Any],
        base_url: str = "http://localhost:1234/v1",
        api_key: str = "not-needed",
    ) -> LLMDecision:
        """Use local OpenAI-compatible server (LM Studio / vLLM / llama.cpp)."""
        prompt = self._build_prompt(symbol, market_context)

        try:
            response = httpx.post(
                f"{base_url}/chat/completions",
                headers={"Authorization": f"Bearer {api_key}"},
                json={
                    "model": self.local_model,
                    "temperature": 0.2,
                    "messages": [
                        {"role": "system", "content": "Respond with valid JSON only."},
                        {"role": "user", "content": prompt},
                    ],
                },
                timeout=45.0,
            )
            response.raise_for_status()
            payload = response.json()
            text = payload["choices"][0]["message"]["content"]
            return self._parse_json_response(symbol, text)
        except Exception as exc:
            return LLMDecision(
                symbol=symbol,
                action="HOLD",
                confidence=0.0,
                rationale=f"Local OpenAI-compatible call failed: {exc}",
                risks=["Local model unavailable"],
                raw_text="",
            )

    def analyze_with_ollama(
        self,
        symbol: str,
        market_context: Dict[str, Any],
        model: Optional[str] = None,
        base_url: str = "http://localhost:11434",
    ) -> LLMDecision:
        """Use Ollama local endpoint."""
        prompt = self._build_prompt(symbol, market_context)
        selected_model = model or self.local_model

        try:
            response = httpx.post(
                f"{base_url}/api/chat",
                json={
                    "model": selected_model,
                    "stream": False,
                    "messages": [
                        {"role": "system", "content": "Respond with valid JSON only."},
                        {"role": "user", "content": prompt},
                    ],
                },
                timeout=60.0,
            )
            response.raise_for_status()
            payload = response.json()
            text = payload.get("message", {}).get("content", "{}")
            return self._parse_json_response(symbol, text)
        except Exception as exc:
            return LLMDecision(
                symbol=symbol,
                action="HOLD",
                confidence=0.0,
                rationale=f"Ollama call failed: {exc}",
                risks=["Ollama not running"],
                raw_text="",
            )

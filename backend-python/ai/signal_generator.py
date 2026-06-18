"""AI signal generator that combines quant context, sentiment, and LLM reasoning."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Dict, Optional

from ai.llm_analysis import LLMAnalyzer, LLMDecision
from ai.sentiment import NewsSentimentAnalyzer, SentimentResult


@dataclass
class AISignal:
    symbol: str
    signal: str
    confidence: float
    sentiment_score: float
    llm_confidence: float
    reason: str
    source: str
    risk_note: str


class AISignalGenerator:
    """Generates final trading signal from sentiment + LLM + market features."""

    def __init__(
        self,
        llm: Optional[LLMAnalyzer] = None,
        sentiment: Optional[NewsSentimentAnalyzer] = None,
    ) -> None:
        self.llm = llm or LLMAnalyzer()
        self.sentiment = sentiment or NewsSentimentAnalyzer()

    def _blend_confidence(self, llm_conf: float, sentiment_conf: float, signal_strength: float) -> float:
        blended = 0.45 * llm_conf + 0.30 * sentiment_conf + 0.25 * signal_strength
        return round(min(max(blended, 0.0), 1.0), 4)

    def _derive_quant_strength(self, market_context: Dict[str, Any]) -> float:
        change_1d = abs(float(market_context.get("change_1d_pct", 0.0)))
        rel_vol = float(market_context.get("relative_volume", 1.0))
        trend_score = abs(float(market_context.get("trend_score", 0.0)))

        strength = min(1.0, (change_1d / 5.0) * 0.4 + (max(rel_vol - 1, 0) / 2.0) * 0.3 + (trend_score / 10.0) * 0.3)
        return round(strength, 4)

    def _resolve_final_signal(self, llm_action: str, sentiment_score: float) -> str:
        llm_action = llm_action.upper()
        if llm_action == "BUY" and sentiment_score < -0.25:
            return "HOLD"
        if llm_action == "SELL" and sentiment_score > 0.25:
            return "HOLD"
        return llm_action if llm_action in {"BUY", "SELL", "HOLD"} else "HOLD"

    def generate(
        self,
        symbol: str,
        market_context: Dict[str, Any],
        company_name: Optional[str] = None,
        backend: str = "openai",
    ) -> AISignal:
        """Generate final AI signal.

        backend:
        - openai: use OpenAI GPT
        - local: use OpenAI-compatible local endpoint
        - ollama: use Ollama local server
        """
        sentiment_result: SentimentResult = self.sentiment.analyze_sentiment(
            symbol,
            company_name=company_name,
            use_finbert_if_available=True,
        )

        llm_context = dict(market_context)
        llm_context["sentiment_score"] = sentiment_result.score
        llm_context["sentiment_label"] = sentiment_result.label
        llm_context["headline_count"] = sentiment_result.article_count

        llm_decision: LLMDecision
        if backend == "local":
            llm_decision = self.llm.analyze_with_local_openai_compatible(symbol, llm_context)
            source = "local-openai-compatible"
        elif backend == "ollama":
            llm_decision = self.llm.analyze_with_ollama(symbol, llm_context)
            source = "ollama"
        else:
            llm_decision = self.llm.analyze_with_openai(symbol, llm_context)
            source = "openai-gpt"

        quant_strength = self._derive_quant_strength(market_context)
        final_signal = self._resolve_final_signal(llm_decision.action, sentiment_result.score)
        confidence = self._blend_confidence(
            llm_conf=llm_decision.confidence,
            sentiment_conf=sentiment_result.confidence,
            signal_strength=quant_strength,
        )

        risk_note = "; ".join(llm_decision.risks[:3]) if llm_decision.risks else "Manage position sizing and stop-loss"

        return AISignal(
            symbol=symbol,
            signal=final_signal,
            confidence=confidence,
            sentiment_score=sentiment_result.score,
            llm_confidence=llm_decision.confidence,
            reason=llm_decision.rationale,
            source=source,
            risk_note=risk_note,
        )

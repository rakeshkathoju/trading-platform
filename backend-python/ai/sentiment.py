"""News sentiment module for equities.

Supports:
- NewsAPI fetch (requires NEWSAPI_KEY)
- Rule-based finance sentiment fallback
- Optional FinBERT scoring when transformers is installed
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from typing import Iterable, List, Optional

import httpx


POSITIVE_WORDS = {
    "beat", "beats", "growth", "surge", "upgrade", "bullish", "profit", "profits",
    "strong", "record", "outperform", "rebound", "expansion", "gain", "gains",
}
NEGATIVE_WORDS = {
    "miss", "misses", "downgrade", "bearish", "loss", "losses", "weak", "fraud",
    "decline", "fall", "falls", "drop", "drops", "lawsuit", "default", "risk",
}


@dataclass
class NewsItem:
    title: str
    source: str
    published_at: str
    url: str
    description: str = ""


@dataclass
class SentimentResult:
    symbol: str
    score: float
    label: str
    confidence: float
    article_count: int
    top_headlines: List[str]


class NewsSentimentAnalyzer:
    def __init__(self, news_api_base: str = "https://newsapi.org/v2/everything") -> None:
        self.news_api_base = news_api_base

    def fetch_news(self, symbol: str, company_name: Optional[str] = None, limit: int = 30) -> List[NewsItem]:
        api_key = os.getenv("NEWSAPI_KEY")
        if not api_key:
            return []

        query = f"{symbol} stock"
        if company_name:
            query = f"({symbol} OR {company_name}) stock OR shares"

        try:
            response = httpx.get(
                self.news_api_base,
                params={
                    "q": query,
                    "language": "en",
                    "sortBy": "publishedAt",
                    "pageSize": min(max(limit, 1), 100),
                    "apiKey": api_key,
                },
                timeout=20.0,
            )
            response.raise_for_status()
            payload = response.json()
            articles = payload.get("articles", [])
        except Exception:
            return []

        news: List[NewsItem] = []
        for article in articles:
            news.append(
                NewsItem(
                    title=str(article.get("title", "")),
                    source=str((article.get("source") or {}).get("name", "Unknown")),
                    published_at=str(article.get("publishedAt", "")),
                    url=str(article.get("url", "")),
                    description=str(article.get("description", "")),
                )
            )
        return news

    def _tokenize(self, text: str) -> Iterable[str]:
        for token in re.findall(r"[A-Za-z]+", text.lower()):
            yield token

    def _rule_based_score(self, texts: List[str]) -> float:
        if not texts:
            return 0.0

        pos_hits = 0
        neg_hits = 0
        for text in texts:
            tokens = set(self._tokenize(text))
            pos_hits += len(tokens.intersection(POSITIVE_WORDS))
            neg_hits += len(tokens.intersection(NEGATIVE_WORDS))

        total = pos_hits + neg_hits
        if total == 0:
            return 0.0

        return (pos_hits - neg_hits) / total

    def _finbert_score(self, texts: List[str]) -> Optional[float]:
        """Optional transformer-based sentiment. Returns None if unavailable."""
        try:
            from transformers import pipeline
        except Exception:
            return None

        if not texts:
            return 0.0

        clf = pipeline("sentiment-analysis", model="ProsusAI/finbert")
        subset = texts[:20]
        score = 0.0
        for out in clf(subset):
            label = str(out.get("label", "neutral")).lower()
            conf = float(out.get("score", 0.5))
            if "positive" in label:
                score += conf
            elif "negative" in label:
                score -= conf
        return score / len(subset)

    def analyze_sentiment(
        self,
        symbol: str,
        company_name: Optional[str] = None,
        use_finbert_if_available: bool = True,
    ) -> SentimentResult:
        news = self.fetch_news(symbol, company_name=company_name)

        texts = [n.title + " " + n.description for n in news]
        score = self._rule_based_score(texts)

        if use_finbert_if_available:
            finbert_score = self._finbert_score(texts)
            if finbert_score is not None:
                score = (score + finbert_score) / 2

        score = max(min(score, 1.0), -1.0)
        if score >= 0.2:
            label = "POSITIVE"
        elif score <= -0.2:
            label = "NEGATIVE"
        else:
            label = "NEUTRAL"

        confidence = min(0.95, 0.45 + abs(score) * 0.5)
        headlines = [n.title for n in news[:5]]

        return SentimentResult(
            symbol=symbol,
            score=round(score, 4),
            label=label,
            confidence=round(confidence, 4),
            article_count=len(news),
            top_headlines=headlines,
        )

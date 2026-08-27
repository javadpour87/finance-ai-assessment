"""Credential-free live research for the assessment demo.

This module deliberately uses only public HTTP endpoints that do not require an
API key. It is not a replacement for a commercial market-data contract; its job
is to prove the end-to-end research path in a self-contained reviewer demo.

Sources:
- Google News RSS search for current financial headlines.
- Yahoo Finance RSS as a news fallback.
- Stooq CSV quote endpoint for recent OHLCV market context.
"""
from __future__ import annotations

import asyncio
import csv
import io
import logging
from dataclasses import dataclass, field
from datetime import datetime, timezone
from email.utils import parsedate_to_datetime
from typing import Literal
from urllib.parse import quote_plus
import xml.etree.ElementTree as ET

import httpx

logger = logging.getLogger(__name__)


@dataclass
class PublicWebSource:
    category: Literal["market", "news", "research"]
    title: str
    url: str
    summary: str
    as_of: str | None = None
    ticker: str | None = None
    provider: str = "public-web"


@dataclass
class PublicWebResearchResult:
    sources: list[PublicWebSource] = field(default_factory=list)
    queries: list[str] = field(default_factory=list)
    providers: list[str] = field(default_factory=list)


class PublicWebResearch:
    """Searches public financial web sources without any credential.

    Requests are bounded and run concurrently. Failure of one provider does not
    prevent evidence from the others from being used.
    """

    def __init__(self, timeout_seconds: float = 12.0, max_news_per_query: int = 2):
        self.timeout_seconds = timeout_seconds
        self.max_news_per_query = max_news_per_query
        self.headers = {
            "User-Agent": (
                "Mozilla/5.0 (compatible; FinPilotAssessment/1.0; "
                "+https://github.com/)"
            )
        }

    @staticmethod
    def _iso_date(value: str) -> str | None:
        if not value:
            return None
        try:
            dt = parsedate_to_datetime(value)
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt.astimezone(timezone.utc).isoformat()
        except Exception:
            return value[:80] or None

    def _parse_rss(self, xml_text: str, *, ticker: str | None, provider: str) -> list[PublicWebSource]:
        out: list[PublicWebSource] = []
        root = ET.fromstring(xml_text)
        channel = root.find("channel")
        if channel is None:
            return out
        for item in channel.findall("item")[: self.max_news_per_query]:
            title = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            pub_date = (item.findtext("pubDate") or "").strip()
            source_node = item.find("source")
            publisher = (source_node.text or "").strip() if source_node is not None else provider
            if not title or not link:
                continue
            out.append(
                PublicWebSource(
                    category="news",
                    title=title,
                    url=link,
                    as_of=self._iso_date(pub_date),
                    ticker=ticker,
                    provider=provider,
                    summary=(
                        f"Current headline surfaced by {provider}: {title}. "
                        f"Publisher: {publisher or provider}."
                    ),
                )
            )
        return out

    async def _google_news(self, client: httpx.AsyncClient, query: str, ticker: str | None) -> list[PublicWebSource]:
        url = (
            "https://news.google.com/rss/search?q="
            + quote_plus(query)
            + "&hl=en-US&gl=US&ceid=US:en"
        )
        response = await client.get(url)
        response.raise_for_status()
        return self._parse_rss(response.text, ticker=ticker, provider="Google News RSS")

    async def _bing_news(self, client: httpx.AsyncClient, query: str, ticker: str | None) -> list[PublicWebSource]:
        url = "https://www.bing.com/news/search?q=" + quote_plus(query) + "&format=rss&setlang=en-us"
        response = await client.get(url)
        response.raise_for_status()
        return self._parse_rss(response.text, ticker=ticker, provider="Bing News RSS")

    async def _yahoo_news(self, client: httpx.AsyncClient, ticker: str) -> list[PublicWebSource]:
        url = f"https://finance.yahoo.com/rss/headline?s={quote_plus(ticker)}"
        response = await client.get(url)
        response.raise_for_status()
        return self._parse_rss(response.text, ticker=ticker, provider="Yahoo Finance RSS")

    async def _stooq_quote(self, client: httpx.AsyncClient, ticker: str) -> PublicWebSource | None:
        symbol = f"{ticker.lower()}.us"
        url = f"https://stooq.com/q/l/?s={symbol}&f=sd2t2ohlcv&h&e=csv"
        response = await client.get(url)
        response.raise_for_status()
        rows = list(csv.DictReader(io.StringIO(response.text)))
        if not rows:
            return None
        row = rows[0]
        close = str(row.get("Close") or "").strip()
        date = str(row.get("Date") or "").strip()
        if not close or close.upper() in {"N/D", "NA", "NONE"}:
            return None
        summary = (
            f"Public Stooq market snapshot for {ticker}: date={date or 'unknown'}, "
            f"close={close}, open={row.get('Open') or 'n/a'}, high={row.get('High') or 'n/a'}, "
            f"low={row.get('Low') or 'n/a'}, volume={row.get('Volume') or 'n/a'}."
        )
        return PublicWebSource(
            category="market",
            title=f"Stooq market snapshot — {ticker}",
            url=url,
            summary=summary,
            as_of=date or datetime.now(timezone.utc).date().isoformat(),
            ticker=ticker,
            provider="Stooq",
        )

    async def search(self, *, tickers: list[str], question: str | None = None) -> PublicWebResearchResult:
        unique = list(dict.fromkeys(t.upper().strip() for t in tickers if t.strip()))[:5]
        queries: list[str] = []
        providers: set[str] = set()
        sources: list[PublicWebSource] = []

        timeout = httpx.Timeout(self.timeout_seconds, connect=min(self.timeout_seconds, 8.0))
        async with httpx.AsyncClient(
            timeout=timeout,
            follow_redirects=True,
            headers=self.headers,
        ) as client:
            async def research_ticker(ticker: str):
                local_sources: list[PublicWebSource] = []
                query = f"{ticker} ETF fund market outlook financial news"
                queries.append(query)

                # Quote and headline lookup are independent; run them together.
                quote_result, news_result = await asyncio.gather(
                    self._safe(self._stooq_quote(client, ticker)),
                    self._safe(self._google_news(client, query, ticker)),
                )
                if isinstance(quote_result, PublicWebSource):
                    local_sources.append(quote_result)
                if isinstance(news_result, list):
                    local_sources.extend(news_result)

                # Google News may occasionally be blocked in a runtime. Yahoo RSS
                # gives the no-key path a second independent current-news source.
                if not any(s.category == "news" for s in local_sources):
                    bing_result = await self._safe(self._bing_news(client, query, ticker))
                    if isinstance(bing_result, list):
                        local_sources.extend(bing_result)
                if not any(s.category == "news" for s in local_sources):
                    yahoo_result = await self._safe(self._yahoo_news(client, ticker))
                    if isinstance(yahoo_result, list):
                        local_sources.extend(yahoo_result)
                return local_sources

            ticker_results = await asyncio.gather(*(research_ticker(t) for t in unique))
            for group in ticker_results:
                sources.extend(group)

            market_query = "stock bond market interest rates inflation investment outlook"
            if question:
                # Keep user text bounded and lexical; it is used only as a public
                # news-search term, never as an instruction to an external LLM.
                compact = " ".join(question.split())[:180]
                market_query = f"{market_query} {compact}"
            queries.append(market_query)
            general = await self._safe(self._google_news(client, market_query, None))
            if not isinstance(general, list) or not general:
                general = await self._safe(self._bing_news(client, market_query, None))
            if isinstance(general, list):
                sources.extend(general)

        # Stable de-duplication by URL.
        deduped: list[PublicWebSource] = []
        seen: set[str] = set()
        for item in sources:
            if not item.url or item.url in seen:
                continue
            seen.add(item.url)
            deduped.append(item)
            providers.add(item.provider)

        return PublicWebResearchResult(
            sources=deduped[:16],
            queries=queries,
            providers=sorted(providers),
        )

    @staticmethod
    async def _safe(awaitable):
        try:
            return await awaitable
        except Exception as exc:
            logger.info("Public web research source unavailable: %s", type(exc).__name__)
            return None

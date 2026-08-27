"""Credential-free public-web research for the assessment demo.

The goal is to make the reviewer demo genuinely research-backed even when no
commercial API key is configured. All sources are public HTTP endpoints and are
clearly labeled as public-web evidence rather than a production market-data
contract.

Research layers:
- Current ETF/company headlines via Google News RSS, with Bing/Yahoo fallbacks.
- Current market history/price metrics via Yahoo Finance chart JSON, with Stooq fallback.
- Macro context (10Y Treasury, effective fed funds, CPI YoY) via FRED CSV.

Requests are bounded, concurrent, source-attributed and fail independently.
"""
from __future__ import annotations

import asyncio
import csv
import html
import io
import json
import logging
import math
import re
import statistics
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from email.utils import parsedate_to_datetime
from typing import Any, Literal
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
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class PublicWebResearchResult:
    sources: list[PublicWebSource] = field(default_factory=list)
    queries: list[str] = field(default_factory=list)
    providers: list[str] = field(default_factory=list)


class PublicWebResearch:
    """Runs bounded live research without credentials.

    This service is intentionally evidence collection only. Portfolio
    calculations remain in FinPilot's deterministic engines.
    """

    def __init__(
        self,
        timeout_seconds: float = 12.0,
        max_news_per_query: int = 3,
        news_max_age_days: int = 45,
    ):
        self.timeout_seconds = timeout_seconds
        self.max_news_per_query = max_news_per_query
        self.news_max_age_days = news_max_age_days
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

    @staticmethod
    def _strip_html(value: str) -> str:
        text = re.sub(r"<[^>]+>", " ", html.unescape(value or ""))
        return " ".join(text.split())

    def _is_recent(self, iso_date: str | None) -> bool:
        if not iso_date:
            return True
        try:
            dt = datetime.fromisoformat(iso_date.replace("Z", "+00:00"))
            if dt.tzinfo is None:
                dt = dt.replace(tzinfo=timezone.utc)
            return dt >= datetime.now(timezone.utc) - timedelta(days=self.news_max_age_days)
        except Exception:
            return True

    def _parse_rss(self, xml_text: str, *, ticker: str | None, provider: str) -> list[PublicWebSource]:
        out: list[PublicWebSource] = []
        root = ET.fromstring(xml_text)
        channel = root.find("channel")
        if channel is None:
            return out
        for item in channel.findall("item"):
            title = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            pub_date = (item.findtext("pubDate") or "").strip()
            description = self._strip_html(item.findtext("description") or "")
            source_node = item.find("source")
            publisher = (source_node.text or "").strip() if source_node is not None else provider
            as_of = self._iso_date(pub_date)
            if not title or not link or not self._is_recent(as_of):
                continue
            excerpt = description[:550] if description and description.lower() not in title.lower() else ""
            summary = f"Current headline surfaced by {provider}: {title}. Publisher: {publisher or provider}."
            if excerpt:
                summary += f" RSS excerpt: {excerpt}"
            out.append(
                PublicWebSource(
                    category="news",
                    title=title,
                    url=link,
                    as_of=as_of,
                    ticker=ticker,
                    provider=provider,
                    summary=summary,
                    metadata={
                        "publisher": publisher or provider,
                        "headline": title,
                        "freshness_days_limit": self.news_max_age_days,
                    },
                )
            )
            if len(out) >= self.max_news_per_query:
                break
        return out

    async def _google_news(self, client: httpx.AsyncClient, query: str, ticker: str | None) -> list[PublicWebSource]:
        # Google News supports the lexical `when:` operator in RSS searches. We
        # still enforce freshness locally so stale items cannot slip through.
        live_query = f"{query} when:30d"
        url = (
            "https://news.google.com/rss/search?q="
            + quote_plus(live_query)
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

    @staticmethod
    def _pct_change(current: float, prior: float | None) -> float | None:
        if prior is None or prior == 0:
            return None
        return ((current / prior) - 1.0) * 100.0

    @staticmethod
    def _nearest_value(series: list[tuple[int, float]], target_ts: int) -> float | None:
        eligible = [(ts, value) for ts, value in series if ts <= target_ts]
        if not eligible:
            return None
        return eligible[-1][1]

    async def _yahoo_market_metrics(self, client: httpx.AsyncClient, ticker: str) -> PublicWebSource | None:
        url = (
            f"https://query1.finance.yahoo.com/v8/finance/chart/{quote_plus(ticker)}"
            "?range=1y&interval=1d&includeAdjustedClose=true&events=div%2Csplits"
        )
        response = await client.get(url)
        response.raise_for_status()
        payload = response.json()
        result = ((payload.get("chart") or {}).get("result") or [None])[0]
        if not result:
            return None

        timestamps = result.get("timestamp") or []
        indicators = result.get("indicators") or {}
        adj = ((indicators.get("adjclose") or [{}])[0].get("adjclose") or [])
        close = ((indicators.get("quote") or [{}])[0].get("close") or [])
        prices = adj if any(v is not None for v in adj) else close
        series: list[tuple[int, float]] = []
        for ts, price in zip(timestamps, prices):
            if ts is None or price is None:
                continue
            try:
                p = float(price)
            except Exception:
                continue
            if math.isfinite(p) and p > 0:
                series.append((int(ts), p))
        if len(series) < 5:
            return None

        latest_ts, latest = series[-1]
        latest_dt = datetime.fromtimestamp(latest_ts, tz=timezone.utc)
        p1m = self._nearest_value(series, int((latest_dt - timedelta(days=30)).timestamp()))
        p3m = self._nearest_value(series, int((latest_dt - timedelta(days=90)).timestamp()))
        p1y = series[0][1] if len(series) >= 120 else None

        daily_returns: list[float] = []
        running_peak = series[0][1]
        max_drawdown = 0.0
        for (_, prev), (_, cur) in zip(series, series[1:]):
            if prev > 0 and cur > 0:
                daily_returns.append(math.log(cur / prev))
            running_peak = max(running_peak, cur)
            drawdown = (cur / running_peak - 1.0) * 100.0
            max_drawdown = min(max_drawdown, drawdown)
        annualized_vol = (
            statistics.stdev(daily_returns) * math.sqrt(252) * 100.0
            if len(daily_returns) >= 20
            else None
        )

        meta = result.get("meta") or {}
        metrics = {
            "ticker": ticker,
            "latest_price": round(latest, 4),
            "currency": meta.get("currency"),
            "exchange": meta.get("exchangeName") or meta.get("fullExchangeName"),
            "as_of": latest_dt.date().isoformat(),
            "return_1m_pct": round(self._pct_change(latest, p1m), 2) if p1m else None,
            "return_3m_pct": round(self._pct_change(latest, p3m), 2) if p3m else None,
            "return_1y_pct": round(self._pct_change(latest, p1y), 2) if p1y else None,
            "annualized_volatility_pct": round(annualized_vol, 2) if annualized_vol is not None else None,
            "max_drawdown_1y_pct": round(max_drawdown, 2),
            "observations": len(series),
        }
        summary = (
            f"Yahoo Finance public market history for {ticker}: latest adjusted price {latest:.2f} "
            f"{metrics['currency'] or ''} as of {metrics['as_of']}; "
            f"1m return={metrics['return_1m_pct']}%, 3m return={metrics['return_3m_pct']}%, "
            f"1y return={metrics['return_1y_pct']}%, annualized 1y volatility={metrics['annualized_volatility_pct']}%, "
            f"1y max drawdown={metrics['max_drawdown_1y_pct']}%."
        )
        return PublicWebSource(
            category="market",
            title=f"Yahoo Finance market metrics — {ticker}",
            url=f"https://finance.yahoo.com/quote/{quote_plus(ticker)}/",
            summary=summary,
            as_of=metrics["as_of"],
            ticker=ticker,
            provider="Yahoo Finance chart",
            metadata=metrics,
        )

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
        try:
            close_num = float(close)
        except Exception:
            return None
        metrics = {
            "ticker": ticker,
            "latest_price": close_num,
            "as_of": date or None,
            "return_1m_pct": None,
            "return_3m_pct": None,
            "return_1y_pct": None,
            "annualized_volatility_pct": None,
            "max_drawdown_1y_pct": None,
        }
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
            metadata=metrics,
        )

    async def _fred_latest(self, client: httpx.AsyncClient, series_id: str, label: str) -> PublicWebSource | None:
        url = f"https://fred.stlouisfed.org/graph/fredgraph.csv?id={quote_plus(series_id)}"
        response = await client.get(url)
        response.raise_for_status()
        rows = list(csv.DictReader(io.StringIO(response.text)))
        valid: list[tuple[str, float]] = []
        for row in rows:
            raw = str(row.get(series_id) or row.get(series_id.upper()) or "").strip()
            date = str(row.get("DATE") or row.get("observation_date") or "").strip()
            if not raw or raw == ".":
                continue
            try:
                valid.append((date, float(raw)))
            except Exception:
                continue
        if not valid:
            return None
        date, value = valid[-1]
        metadata: dict[str, Any] = {"series_id": series_id, "value": value, "as_of": date}
        if series_id == "CPIAUCSL" and len(valid) >= 13:
            prior = valid[-13][1]
            if prior:
                metadata["yoy_pct"] = round(((value / prior) - 1.0) * 100.0, 2)
        if "yoy_pct" in metadata:
            summary = f"FRED {label}: index={value:.2f} as of {date}; 12-month change={metadata['yoy_pct']:.2f}%."
        else:
            summary = f"FRED {label}: {value:.2f}% as of {date}."
        return PublicWebSource(
            category="research",
            title=f"FRED — {label}",
            url=f"https://fred.stlouisfed.org/series/{series_id}",
            summary=summary,
            as_of=date,
            provider="FRED",
            metadata=metadata,
        )

    async def _market_source(self, client: httpx.AsyncClient, ticker: str) -> PublicWebSource | None:
        yahoo = await self._safe(self._yahoo_market_metrics(client, ticker))
        if isinstance(yahoo, PublicWebSource):
            return yahoo
        stooq = await self._safe(self._stooq_quote(client, ticker))
        return stooq if isinstance(stooq, PublicWebSource) else None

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

                market_result, news_result = await asyncio.gather(
                    self._market_source(client, ticker),
                    self._safe(self._google_news(client, query, ticker)),
                )
                if isinstance(market_result, PublicWebSource):
                    local_sources.append(market_result)
                if isinstance(news_result, list):
                    local_sources.extend(news_result)

                if not any(s.category == "news" for s in local_sources):
                    bing_result = await self._safe(self._bing_news(client, query, ticker))
                    if isinstance(bing_result, list):
                        local_sources.extend(bing_result)
                if not any(s.category == "news" for s in local_sources):
                    yahoo_result = await self._safe(self._yahoo_news(client, ticker))
                    if isinstance(yahoo_result, list):
                        local_sources.extend(yahoo_result)
                return local_sources

            ticker_task = asyncio.gather(*(research_ticker(t) for t in unique))
            macro_task = asyncio.gather(
                self._safe(self._fred_latest(client, "DGS10", "10-Year Treasury Constant Maturity Rate")),
                self._safe(self._fred_latest(client, "DFF", "Effective Federal Funds Rate")),
                self._safe(self._fred_latest(client, "CPIAUCSL", "Consumer Price Index")),
            )
            ticker_results, macro_results = await asyncio.gather(ticker_task, macro_task)
            for group in ticker_results:
                sources.extend(group)
            for macro in macro_results:
                if isinstance(macro, PublicWebSource):
                    sources.append(macro)

            market_query = "stock bond market interest rates inflation investment outlook"
            if question:
                compact = " ".join(question.split())[:180]
                market_query = f"{market_query} {compact}"
            queries.append(market_query)
            general = await self._safe(self._google_news(client, market_query, None))
            if not isinstance(general, list) or not general:
                general = await self._safe(self._bing_news(client, market_query, None))
            if isinstance(general, list):
                sources.extend(general)

        deduped: list[PublicWebSource] = []
        seen: set[str] = set()
        for item in sources:
            key = item.url or json.dumps(item.metadata, sort_keys=True, default=str)
            if not key or key in seen:
                continue
            seen.add(key)
            deduped.append(item)
            providers.add(item.provider)

        # Keep a balanced evidence bundle rather than letting headlines crowd out
        # market/macro evidence. The result is still bounded for prompt cost.
        market = [s for s in deduped if s.category == "market"][:5]
        macro = [s for s in deduped if s.category == "research"][:4]
        news = [s for s in deduped if s.category == "news"][:9]
        balanced = market + macro + news

        return PublicWebResearchResult(
            sources=balanced[:18],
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

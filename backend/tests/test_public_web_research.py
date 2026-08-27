import asyncio
from datetime import datetime, timezone

from app.agents.public_web_research import PublicWebResearch, PublicWebSource


RSS = """<?xml version='1.0' encoding='UTF-8'?>
<rss version='2.0'><channel>
  <item>
    <title>VTI headline example</title>
    <link>https://example.com/vti-news</link>
    <pubDate>Wed, 26 Aug 2026 12:00:00 GMT</pubDate>
    <source>Example Finance</source>
    <description>Current market context for the fund.</description>
  </item>
</channel></rss>
"""


def test_parse_rss_builds_live_source():
    researcher = PublicWebResearch(news_max_age_days=3650)
    items = researcher._parse_rss(RSS, ticker="VTI", provider="Google News RSS")
    assert len(items) == 1
    assert items[0].category == "news"
    assert items[0].ticker == "VTI"
    assert items[0].url == "https://example.com/vti-news"
    assert "VTI headline example" in items[0].summary
    assert items[0].metadata["publisher"] == "Example Finance"


def test_search_aggregates_market_news_and_macro_without_api_key(monkeypatch):
    researcher = PublicWebResearch()

    async def fake_market(client, ticker):
        return PublicWebSource(
            category="market",
            title=f"Market {ticker}",
            url=f"https://example.com/{ticker}/market",
            summary=f"Live market metrics for {ticker}",
            ticker=ticker,
            provider="Yahoo Finance chart",
            metadata={"ticker": ticker, "latest_price": 100.0, "return_1y_pct": 8.0},
        )

    async def fake_google(client, query, ticker):
        return [
            PublicWebSource(
                category="news",
                title=f"News {ticker or 'MARKET'}",
                url=f"https://example.com/{ticker or 'market'}/news",
                summary="Current headline",
                ticker=ticker,
                provider="Google News RSS",
            )
        ]

    async def fake_fred(client, series_id, label):
        return PublicWebSource(
            category="research",
            title=f"FRED {series_id}",
            url=f"https://example.com/fred/{series_id}",
            summary=f"Macro {label}",
            provider="FRED",
            metadata={"series_id": series_id, "value": 4.0},
        )

    monkeypatch.setattr(researcher, "_market_source", fake_market)
    monkeypatch.setattr(researcher, "_google_news", fake_google)
    monkeypatch.setattr(researcher, "_fred_latest", fake_fred)

    result = asyncio.run(
        researcher.search(tickers=["VTI", "VXUS", "BND"], question="15 year retirement")
    )
    assert sum(s.category == "market" for s in result.sources) == 3
    assert sum(s.category == "research" for s in result.sources) == 3
    assert sum(s.category == "news" for s in result.sources) >= 3
    assert "Yahoo Finance chart" in result.providers
    assert "Google News RSS" in result.providers
    assert "FRED" in result.providers
    assert len(result.queries) == 4

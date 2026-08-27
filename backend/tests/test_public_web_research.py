import asyncio

from app.agents.public_web_research import PublicWebResearch, PublicWebSource


RSS = """<?xml version='1.0' encoding='UTF-8'?>
<rss version='2.0'><channel>
  <item>
    <title>VTI headline example</title>
    <link>https://example.com/vti-news</link>
    <pubDate>Wed, 26 Aug 2026 12:00:00 GMT</pubDate>
    <source>Example Finance</source>
  </item>
</channel></rss>
"""


def test_parse_rss_builds_live_source():
    researcher = PublicWebResearch()
    items = researcher._parse_rss(RSS, ticker="VTI", provider="Google News RSS")
    assert len(items) == 1
    assert items[0].category == "news"
    assert items[0].ticker == "VTI"
    assert items[0].url == "https://example.com/vti-news"
    assert "VTI headline example" in items[0].summary


def test_search_aggregates_public_sources_without_api_key(monkeypatch):
    researcher = PublicWebResearch()

    async def fake_quote(client, ticker):
        return PublicWebSource(
            category="market",
            title=f"Quote {ticker}",
            url=f"https://example.com/{ticker}/quote",
            summary=f"Live quote for {ticker}",
            ticker=ticker,
            provider="Stooq",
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

    monkeypatch.setattr(researcher, "_stooq_quote", fake_quote)
    monkeypatch.setattr(researcher, "_google_news", fake_google)

    result = asyncio.run(
        researcher.search(tickers=["VTI", "VXUS", "BND"], question="15 year retirement")
    )
    assert len(result.sources) >= 6
    assert any(s.category == "market" for s in result.sources)
    assert any(s.category == "news" for s in result.sources)
    assert "Stooq" in result.providers
    assert "Google News RSS" in result.providers
    assert len(result.queries) == 4

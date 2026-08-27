import pytest

from app.agents.google_search_research import GoogleSearchResearch


def test_google_grounding_parser_extracts_text_citations_and_queries():
    candidate = {
        "content": {"parts": [{"text": "Grounded result"}]},
        "groundingMetadata": {
            "webSearchQueries": ["VTI latest research"],
            "groundingChunks": [
                {"web": {"title": "Source A", "uri": "https://example.com/a"}},
                {"web": {"title": "Source A duplicate", "uri": "https://example.com/a"}},
                {"web": {"title": "Source B", "uri": "https://example.com/b"}},
            ],
        },
    }
    assert GoogleSearchResearch._extract_text(candidate) == "Grounded result"
    citations, queries = GoogleSearchResearch._extract_citations(candidate)
    assert [c.url for c in citations] == ["https://example.com/a", "https://example.com/b"]
    assert queries == ["VTI latest research"]


class _FakeHTTPResponse:
    def __init__(self, status_code: int, payload: dict):
        self.status_code = status_code
        self._payload = payload
        self.headers = {}

    def json(self):
        return self._payload


class _FakeAsyncClient:
    response = None
    responses = []

    def __init__(self, *args, **kwargs):
        pass

    async def __aenter__(self):
        return self

    async def __aexit__(self, exc_type, exc, tb):
        return False

    async def post(self, *args, **kwargs):
        if type(self).responses:
            return type(self).responses.pop(0)
        return type(self).response


@pytest.mark.asyncio
async def test_live_search_requires_verified_query_metadata_and_web_citations(monkeypatch):
    import app.agents.google_search_research as module
    from app.core.exceptions import FinPilotException

    _FakeAsyncClient.responses = []
    _FakeAsyncClient.response = _FakeHTTPResponse(
        200,
        {
            "candidates": [
                {
                    "content": {"parts": [{"text": "Model text with no verified web grounding"}]},
                    "groundingMetadata": {"webSearchQueries": [], "groundingChunks": []},
                }
            ]
        },
    )
    monkeypatch.setattr(module.httpx, "AsyncClient", _FakeAsyncClient)

    with pytest.raises(FinPilotException) as exc:
        await GoogleSearchResearch().search(api_key="test-key", query="current VTI news")
    assert exc.value.status_code == 502
    assert "verified" in exc.value.message.lower()


@pytest.mark.asyncio
async def test_live_search_accepts_only_grounded_web_result(monkeypatch):
    import app.agents.google_search_research as module

    _FakeAsyncClient.responses = []
    _FakeAsyncClient.response = _FakeHTTPResponse(
        200,
        {
            "candidates": [
                {
                    "content": {"parts": [{"text": "Verified current research"}]},
                    "groundingMetadata": {
                        "webSearchQueries": ["VTI current market news"],
                        "groundingChunks": [
                            {"web": {"title": "Primary source", "uri": "https://example.com/current"}}
                        ],
                    },
                }
            ]
        },
    )
    monkeypatch.setattr(module.httpx, "AsyncClient", _FakeAsyncClient)

    result = await GoogleSearchResearch().search(api_key="test-key", query="current VTI news")
    assert result.queries == ["VTI current market news"]
    assert [item.url for item in result.citations] == ["https://example.com/current"]
    assert result.text == "Verified current research"


@pytest.mark.asyncio
async def test_live_search_falls_forward_to_current_supported_model(monkeypatch):
    import app.agents.google_search_research as module

    _FakeAsyncClient.response = None
    _FakeAsyncClient.responses = [
        _FakeHTTPResponse(404, {"error": {"message": "models/gemini-3.7-flash is not available for this account"}}),
        _FakeHTTPResponse(200, {
            "candidates": [{
                "content": {"parts": [{"text": "Verified current research"}]},
                "groundingMetadata": {
                    "webSearchQueries": ["VTI current market news"],
                    "groundingChunks": [
                        {"web": {"title": "Current source", "uri": "https://example.com/current"}}
                    ],
                },
            }]
        }),
    ]
    monkeypatch.setattr(module.httpx, "AsyncClient", _FakeAsyncClient)

    result = await GoogleSearchResearch(
        fallback_models=("gemini-3.7-flash", "gemini-3.6-flash")
    ).search(api_key="test-key", query="current VTI news")
    assert result.model == "gemini-3.6-flash"
    assert result.queries == ["VTI current market news"]
    assert result.citations[0].url == "https://example.com/current"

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

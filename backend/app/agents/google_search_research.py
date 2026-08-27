"""Ephemeral BYOK research using Gemini Grounding with Google Search.

The caller supplies a Google Gemini API key for a single request. The key is
never persisted, cached, logged, or returned to the client.
"""
from __future__ import annotations

from dataclasses import dataclass, field
import logging
from typing import Any

import httpx

from app.core.exceptions import FinPilotException

logger = logging.getLogger(__name__)


@dataclass
class WebCitation:
    title: str
    url: str


@dataclass
class GoogleResearchResult:
    text: str
    citations: list[WebCitation] = field(default_factory=list)
    queries: list[str] = field(default_factory=list)
    model: str = "gemini-2.5-flash"


class GoogleSearchResearch:
    """Runs live Google Search grounding through the Gemini REST API."""

    endpoint_template = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        "{model}:generateContent"
    )

    def __init__(self, model: str = "gemini-2.5-flash", timeout_seconds: float = 28.0):
        self.model = model
        self.timeout_seconds = timeout_seconds

    @staticmethod
    def _extract_text(candidate: dict[str, Any]) -> str:
        parts = (candidate.get("content") or {}).get("parts") or []
        return "\n".join(str(p.get("text", "")) for p in parts if p.get("text")).strip()

    @staticmethod
    def _extract_citations(candidate: dict[str, Any]) -> tuple[list[WebCitation], list[str]]:
        meta = candidate.get("groundingMetadata") or {}
        citations: list[WebCitation] = []
        seen: set[str] = set()
        for chunk in meta.get("groundingChunks") or []:
            web = chunk.get("web") or {}
            url = str(web.get("uri") or "").strip()
            if not url or url in seen:
                continue
            seen.add(url)
            citations.append(
                WebCitation(
                    title=str(web.get("title") or "Google Search source").strip(),
                    url=url,
                )
            )
        queries = [str(q) for q in (meta.get("webSearchQueries") or []) if str(q).strip()]
        return citations, queries

    async def search(self, *, api_key: str, query: str) -> GoogleResearchResult:
        key = (api_key or "").strip()
        if not key:
            raise FinPilotException(message="Google Gemini API key was not supplied", status_code=422)

        payload = {
            "contents": [{"parts": [{"text": query}]}],
            "tools": [{"google_search": {}}],
            "generationConfig": {
                "temperature": 0.1,
                "maxOutputTokens": 1800,
            },
        }
        url = self.endpoint_template.format(model=self.model)
        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                response = await client.post(
                    url,
                    headers={
                        "x-goog-api-key": key,
                        "Content-Type": "application/json",
                    },
                    json=payload,
                )
            if response.status_code >= 400:
                # Do not include response headers or request material; only return a
                # bounded provider error message and never expose the submitted key.
                detail = ""
                try:
                    detail = str((response.json().get("error") or {}).get("message") or "")
                except Exception:
                    detail = ""
                raise FinPilotException(
                    message=f"Google Search grounding failed (HTTP {response.status_code})"
                    + (f": {detail[:300]}" if detail else ""),
                    status_code=502,
                )
            data = response.json()
            candidates = data.get("candidates") or []
            if not candidates:
                raise FinPilotException(message="Google Search grounding returned no candidate", status_code=502)
            candidate = candidates[0]
            text = self._extract_text(candidate)
            citations, queries = self._extract_citations(candidate)
            if not text:
                raise FinPilotException(message="Google Search grounding returned no research text", status_code=502)
            # A BYOK request is advertised as *live Google Search*. Do not accept a
            # model-only answer as live research. Grounding metadata must prove that
            # a web search ran and must provide at least one retrievable web source.
            if not queries:
                raise FinPilotException(
                    message="Gemini returned an answer but no Google Search query metadata; live search was not verified",
                    status_code=502,
                )
            if not citations:
                raise FinPilotException(
                    message="Google Search grounding returned no web citations; live research was not verified",
                    status_code=502,
                )
            return GoogleResearchResult(
                text=text,
                citations=citations,
                queries=queries,
                model=self.model,
            )
        except FinPilotException:
            raise
        except Exception as exc:
            logger.warning("Google Search grounding unavailable: %s", type(exc).__name__)
            raise FinPilotException(message="Google Search grounding request failed", status_code=502) from exc

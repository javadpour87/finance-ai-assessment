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
    model: str = "gemini-3.7-flash"


class GoogleSearchResearch:
    """Runs live Google Search grounding through the Gemini REST API.

    Current Gemini model availability can vary by account/rollout. Live BYOK mode
    therefore tries a short ordered set of currently supported Google Search
    grounding models and only accepts a response that proves web search ran.
    """

    endpoint_template = (
        "https://generativelanguage.googleapis.com/v1beta/models/"
        "{model}:generateContent"
    )

    def __init__(
        self,
        model: str | None = None,
        timeout_seconds: float = 28.0,
        fallback_models: tuple[str, ...] = ("gemini-3.7-flash", "gemini-3.6-flash", "gemini-3.5-flash"),
    ):
        if model:
            self.models = (model,) + tuple(m for m in fallback_models if m != model)
        else:
            self.models = fallback_models
        self.model = self.models[0]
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

    @staticmethod
    def _provider_error(response: httpx.Response) -> str:
        try:
            return str((response.json().get("error") or {}).get("message") or "")[:300]
        except Exception:
            return ""

    @staticmethod
    def _is_model_availability_error(status_code: int, detail: str) -> bool:
        low = detail.lower()
        return status_code == 404 or (
            status_code in {400, 403}
            and "model" in low
            and any(token in low for token in ("not found", "not available", "no longer available", "unsupported"))
        )

    async def search(self, *, api_key: str, query: str) -> GoogleResearchResult:
        key = (api_key or "").strip()
        if not key:
            raise FinPilotException(message="Google Gemini API key was not supplied", status_code=422)

        payload = {
            "contents": [{"parts": [{"text": query}]}],
            "tools": [{"google_search": {}}],
            "generationConfig": {"maxOutputTokens": 1800},
        }

        attempted: list[str] = []
        last_detail = ""
        try:
            async with httpx.AsyncClient(timeout=self.timeout_seconds) as client:
                for model in self.models:
                    attempted.append(model)
                    url = self.endpoint_template.format(model=model)
                    response = await client.post(
                        url,
                        headers={
                            "x-goog-api-key": key,
                            "Content-Type": "application/json",
                        },
                        json=payload,
                    )
                    if response.status_code >= 400:
                        detail = self._provider_error(response)
                        last_detail = detail
                        if self._is_model_availability_error(response.status_code, detail):
                            logger.info("Gemini model unavailable for BYOK search; trying next supported model: %s", model)
                            continue
                        raise FinPilotException(
                            message=f"Google Search grounding failed (HTTP {response.status_code})"
                            + (f": {detail}" if detail else ""),
                            status_code=502,
                        )

                    data = response.json()
                    candidates = data.get("candidates") or []
                    if not candidates:
                        last_detail = f"{model} returned no candidate"
                        continue
                    candidate = candidates[0]
                    text = self._extract_text(candidate)
                    citations, queries = self._extract_citations(candidate)
                    if text and queries and citations:
                        self.model = model
                        return GoogleResearchResult(
                            text=text,
                            citations=citations,
                            queries=queries,
                            model=model,
                        )
                    last_detail = f"{model} did not return verified Google Search grounding metadata"

            raise FinPilotException(
                message=(
                    "Google Search grounding could not produce a verified live result with the currently supported "
                    f"models ({', '.join(attempted)})."
                    + (f" Last provider detail: {last_detail}" if last_detail else "")
                ),
                status_code=502,
            )
        except FinPilotException:
            raise
        except Exception as exc:
            logger.warning("Google Search grounding unavailable: %s", type(exc).__name__)
            raise FinPilotException(message="Google Search grounding request failed", status_code=502) from exc

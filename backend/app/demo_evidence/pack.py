"""Seed a small, explicitly non-live RAG evidence pack per authenticated user."""
from __future__ import annotations

import logging
from typing import Any

from app.document_intelligence.models import Document, DocumentMetadata

logger = logging.getLogger(__name__)
_SEEDED_USERS: set[int] = set()

# These are original assessment summaries, not copied market content and not live
# market claims. Their purpose is to make the RAG pipeline demonstrable without
# requiring a reviewer to provide any external credential.
PACK: list[dict[str, Any]] = [
    {
        "ticker": "VTI",
        "doc_type": "assessment-fund-research",
        "source": "FinPilot self-contained research snapshot — VTI structure",
        "section": "Fund structure",
        "text": (
            "VTI is represented in this assessment evidence pack as broad U.S. equity exposure. "
            "A broad-market equity fund can diversify company-specific risk across many holdings, "
            "but it does not remove equity-market drawdown risk or geographic concentration in the United States. "
            "For long-horizon planning, the portfolio weight assigned to U.S. equities should be evaluated together "
            "with non-U.S. equity and fixed-income exposure. This is a static educational snapshot, not live market data."
        ),
    },
    {
        "ticker": "VTI",
        "doc_type": "assessment-news-context",
        "source": "FinPilot self-contained research snapshot — VTI watch themes",
        "section": "Research watch themes",
        "text": (
            "For a broad U.S. equity allocation, research themes worth checking in a live news workflow include earnings breadth, "
            "interest-rate expectations, valuation changes, and concentration in the largest index constituents. "
            "These are research themes only; this snapshot intentionally makes no claim about today's market conditions or headlines."
        ),
    },
    {
        "ticker": "VXUS",
        "doc_type": "assessment-fund-research",
        "source": "FinPilot self-contained research snapshot — VXUS structure",
        "section": "Fund structure",
        "text": (
            "VXUS is represented in this assessment evidence pack as diversified equity exposure outside the United States. "
            "International equities can broaden geographic diversification, while adding currency, country, regulatory, and regional-cycle risks. "
            "The strategic role of ex-U.S. equity exposure should be assessed relative to the investor's horizon, risk tolerance, "
            "and existing U.S. equity concentration. This is a static educational snapshot, not live market data."
        ),
    },
    {
        "ticker": "VXUS",
        "doc_type": "assessment-news-context",
        "source": "FinPilot self-contained research snapshot — VXUS watch themes",
        "section": "Research watch themes",
        "text": (
            "For international equity exposure, a live research workflow should check currency moves, regional growth, central-bank policy, "
            "geopolitical developments, and dispersion between developed and emerging markets. "
            "This snapshot lists monitoring themes and does not state that any specific event is currently occurring."
        ),
    },
    {
        "ticker": "BND",
        "doc_type": "assessment-fund-research",
        "source": "FinPilot self-contained research snapshot — BND structure",
        "section": "Fund structure",
        "text": (
            "BND is represented in this assessment evidence pack as broad U.S. investment-grade bond exposure. "
            "High-quality bonds may provide portfolio ballast relative to equities, but bond values remain exposed to interest-rate duration, "
            "yield-curve, inflation, and credit-spread risks. Its strategic weight should be considered alongside the investor's liquidity needs, "
            "risk tolerance, and time horizon. This is a static educational snapshot, not live market data."
        ),
    },
    {
        "ticker": "BND",
        "doc_type": "assessment-news-context",
        "source": "FinPilot self-contained research snapshot — BND watch themes",
        "section": "Research watch themes",
        "text": (
            "For diversified bond exposure, a live research workflow should check policy-rate expectations, inflation data, Treasury-yield moves, "
            "credit spreads, and duration sensitivity. This snapshot provides research themes only and deliberately avoids presenting stale headlines as current news."
        ),
    },
]


async def ensure_demo_evidence_for_user(user_id: int) -> int:
    """Clone the evidence pack into the existing user-scoped in-memory RAG store."""
    if user_id in _SEEDED_USERS:
        return 0

    # Lazy imports avoid a module cycle: documents owns the application's RAG
    # components and this function only seeds those existing components.
    from app.api.v1.documents import chunker, embedder, vector_store

    chunks = []
    for idx, item in enumerate(PACK, start=1):
        metadata = DocumentMetadata(
            source=item["source"],
            doc_type=item["doc_type"],
            ticker=item["ticker"],
            date=None,
            user_id=user_id,
            custom={
                "assessment_demo": True,
                "live": False,
                "pack_item": idx,
                "section": item["section"],
            },
        )
        doc = Document(raw_text=item["text"], metadata=metadata)
        doc_chunks = chunker.chunk_document(doc)
        embeddings = await embedder.embed_batch([c.text for c in doc_chunks])
        for chunk, embedding in zip(doc_chunks, embeddings):
            chunk.embedding = embedding
        chunks.extend(doc_chunks)

    await vector_store.add_chunks(chunks)
    _SEEDED_USERS.add(user_id)
    logger.info("Seeded %s self-contained RAG chunks for user %s", len(chunks), user_id)
    return len(chunks)

from fastapi import APIRouter, Depends
from sqlalchemy.ext.asyncio import AsyncSession

from app.agents.investment_strategy import (
    InvestmentStrategyAgent,
    InvestmentStrategyRequest,
    InvestmentStrategyResponse,
)
from app.ai.gateway import AIGatewayService
from app.api.deps import get_current_user
from app.core.database import get_db
from app.document_intelligence.retriever import HybridRetriever
from app.demo_evidence.pack import ensure_demo_evidence_for_user
from app.market_data.service import MarketDataService
from app.agents.public_web_research import PublicWebResearch
from app.schemas.user import UserProfileResponse

# Reuse the existing user-scoped document retriever. Importing it here avoids
# duplicating the document store/business logic used by the current RAG API.
from app.api.v1.documents import rag_engine

router = APIRouter()

_strategy_agent = InvestmentStrategyAgent(
    gateway=AIGatewayService(),
    market_data_service=MarketDataService(),
    rag_retriever=rag_engine.retriever,
    rag_seed_hook=ensure_demo_evidence_for_user,
    public_web_researcher=PublicWebResearch(),
)


def get_investment_strategy_agent() -> InvestmentStrategyAgent:
    return _strategy_agent


@router.post("/investment-strategy", response_model=InvestmentStrategyResponse)
async def investment_strategy(
    request: InvestmentStrategyRequest,
    current_user: UserProfileResponse = Depends(get_current_user),
    db: AsyncSession = Depends(get_db),
    agent: InvestmentStrategyAgent = Depends(get_investment_strategy_agent),
):
    """Build a grounded long-term strategy for an authenticated user's portfolio."""
    return await agent.analyze(db=db, user_id=current_user.id, request=request)

import json
import pytest

from app.ai.models import AITool
from app.ai.tool_registry import ToolExecutionContext, ToolRegistry
from app.agents.base import BaseAgent
from app.agents.models import AgentConfig


@pytest.mark.asyncio
async def test_tool_execution_context_is_injected_out_of_band():
    registry = ToolRegistry()
    registry.register(
        AITool(name="owned_resource", description="test", parameters={"type": "object", "properties": {}}),
        lambda: None,
    )

    async def callback(resource_id: int, context=None):
        return {"resource_id": resource_id, "user_id": context.user_id}

    registry.register(
        AITool(
            name="secure_resource",
            description="secure test",
            parameters={
                "type": "object",
                "properties": {"resource_id": {"type": "integer"}},
                "required": ["resource_id"],
            },
        ),
        callback,
    )

    result = await registry.execute_tool(
        "secure_resource",
        {"resource_id": 7},
        context=ToolExecutionContext(user_id=42),
    )
    assert json.loads(result) == {"resource_id": 7, "user_id": 42}


class CapturingGateway:
    def __init__(self):
        self.kwargs = None

    async def chat(self, **kwargs):
        self.kwargs = kwargs
        return "ok"


@pytest.mark.asyncio
async def test_agent_temperature_reaches_gateway():
    gateway = CapturingGateway()
    agent = BaseAgent(
        AgentConfig(
            name="test_agent",
            description="test",
            system_prompt_name="test_prompt",
            allowed_tools=[],
            temperature=0.25,
        ),
        gateway,
    )
    result = await agent.chat("session", "hello", tool_context=ToolExecutionContext(user_id=1))
    assert result == "ok"
    assert gateway.kwargs["temperature"] == 0.25
    assert gateway.kwargs["tool_context"].user_id == 1


@pytest.mark.asyncio
async def test_finnhub_news_uses_rolling_date_window(monkeypatch):
    from datetime import date, timedelta
    from app.market_data.adapters.finnhub_adapter import FinnhubAdapter

    adapter = FinnhubAdapter(api_key="test-key")
    captured = {}

    async def fake_get_auth(endpoint: str, params: dict | None = None):
        captured["endpoint"] = endpoint
        captured["params"] = params or {}
        return []

    monkeypatch.setattr(adapter, "_get_auth", fake_get_auth)
    result = await adapter.get_market_news("AAPL", limit=3)

    assert result == []
    assert captured["endpoint"] == "/company-news"
    assert captured["params"]["to"] == date.today().isoformat()
    assert captured["params"]["from"] == (date.today() - timedelta(days=30)).isoformat()

import logging
from typing import AsyncGenerator
from app.ai.gateway import AIGatewayService
from app.agents.models import AgentConfig
from app.core.exceptions import FinPilotException

logger = logging.getLogger(__name__)

class BaseAgent:
    """
    Abstract Base Class for Financial Agents.
    Encapsulates a specific configuration (tools, prompt, temperature)
    and executes via the standard AI Gateway.
    """
    def __init__(self, config: AgentConfig, gateway: AIGatewayService):
        self.config = config
        self.gateway = gateway
        
    def _get_namespaced_session(self, user_session_id: str) -> str:
        # Isolate memory by prefixing with agent name
        return f"{self.config.name}::{user_session_id}"

    async def chat(self, user_session_id: str, user_input: str, tool_context=None) -> str:
        logger.info(f"Agent {self.config.name} handling request for session {user_session_id}")
        session_id = self._get_namespaced_session(user_session_id)
        
        return await self.gateway.chat(
            session_id=session_id,
            user_input=user_input,
            system_prompt_name=self.config.system_prompt_name,
            allowed_tools=self.config.allowed_tools,
            temperature=self.config.temperature,
            tool_context=tool_context
        )

    async def chat_stream(self, user_session_id: str, user_input: str) -> AsyncGenerator[str, None]:
        logger.info(f"Agent {self.config.name} streaming request for session {user_session_id}")
        session_id = self._get_namespaced_session(user_session_id)
        
        async for chunk in self.gateway.chat_stream(
            session_id=session_id,
            user_input=user_input,
            system_prompt_name=self.config.system_prompt_name,
            allowed_tools=self.config.allowed_tools,
            temperature=self.config.temperature
        ):
            yield chunk

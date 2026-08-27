import logging
import asyncio
from typing import List, AsyncGenerator
from tenacity import retry, stop_after_attempt, wait_exponential, retry_if_exception_type

try:
    from google import genai
    from google.genai import types
except ImportError:
    genai = None
    types = None

from app.core.config import settings
from app.ai.models import AIMessage, AIResponse, AITool
from app.ai.providers.base import AIProviderInterface
from app.core.exceptions import FinPilotException

logger = logging.getLogger(__name__)


class GeminiProvider(AIProviderInterface):
    def __init__(self, api_key: str = None, model: str | None = None):
        configured_key = api_key or settings.GEMINI_API_KEY
        self.is_configured = bool(configured_key and configured_key != "your_gemini_api_key_here")
        self.api_key = configured_key or ""
        self.default_model = model or "gemini-3.7-flash"
        self.client = None
        if self.is_configured:
            if genai is None:
                raise RuntimeError("google-genai is required when GEMINI_API_KEY is configured")
            self.client = genai.Client(api_key=self.api_key)
        else:
            logger.warning("Gemini API key is not configured; deterministic fallback will be used.")

    def _require_sdk(self):
        if not self.is_configured or self.client is None or types is None:
            raise FinPilotException(message="Gemini provider is not configured", status_code=503)

    def _convert_messages(self, messages: List[AIMessage]) -> tuple:
        self._require_sdk()
        system_instructions = []
        contents = []
        for msg in messages:
            if msg.role == "system":
                system_instructions.append(msg.content)
            elif msg.role in ["user", "model"]:
                contents.append(types.Content(role=msg.role, parts=[types.Part.from_text(text=msg.content)]))
            elif msg.role == "tool":
                contents.append(types.Content(role="user", parts=[types.Part.from_function_response(name=msg.name, response={"result": msg.content})]))
        return ("\n".join(system_instructions) if system_instructions else None), contents

    def _convert_tools(self, tools: List[AITool]):
        self._require_sdk()
        if not tools:
            return None
        funcs = [types.FunctionDeclaration(name=t.name, description=t.description, parameters=t.parameters) for t in tools]
        return [types.Tool(function_declarations=funcs)]

    @retry(stop=stop_after_attempt(3), wait=wait_exponential(multiplier=1, min=2, max=10), retry=retry_if_exception_type(Exception), reraise=True)
    async def _execute_generate(self, contents, config):
        self._require_sdk()
        return await self.client.aio.models.generate_content(model=self.default_model, contents=contents, config=config)

    async def generate_content(self, messages: List[AIMessage], tools: List[AITool] = None, temperature: float = 0.7, max_tokens: int = 1024) -> AIResponse:
        self._require_sdk()
        sys_inst, contents = self._convert_messages(messages)
        config = types.GenerateContentConfig(temperature=temperature, max_output_tokens=max_tokens, tools=self._convert_tools(tools), system_instruction=sys_inst)
        try:
            response = await asyncio.wait_for(self._execute_generate(contents, config), timeout=30.0)
            return AIResponse(content=response.text or "", tokens_used=response.usage_metadata.total_token_count if response.usage_metadata else 0, raw_response=response)
        except Exception as e:
            logger.error("Gemini API Error: %s", e)
            raise FinPilotException(message=f"Gemini API Error: {e}", status_code=500)

    async def generate_stream(self, messages: List[AIMessage], tools: List[AITool] = None, temperature: float = 0.7, max_tokens: int = 1024) -> AsyncGenerator[str, None]:
        self._require_sdk()
        sys_inst, contents = self._convert_messages(messages)
        config = types.GenerateContentConfig(temperature=temperature, max_output_tokens=max_tokens, tools=self._convert_tools(tools), system_instruction=sys_inst)
        try:
            response_stream = self.client.aio.models.generate_content_stream(model=self.default_model, contents=contents, config=config)
            async for chunk in response_stream:
                if chunk.text:
                    yield chunk.text
        except Exception as e:
            logger.error("Gemini API Streaming Error: %s", e)
            raise FinPilotException(message=f"Gemini API Streaming Error: {e}", status_code=500)

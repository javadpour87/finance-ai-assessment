import time
import logging
import json
import asyncio
from typing import List, Dict, Any, AsyncGenerator

try:
    from google.genai import types
except ImportError:
    types = None

from app.core.exceptions import FinPilotException
from app.ai.models import AIMessage, AIResponse
from app.ai.providers.gemini import GeminiProvider
from app.ai.prompt_manager import PromptManager
from app.ai.memory_manager import MemoryManager
from app.ai.tool_registry import ToolRegistry
from app.ai.safety import SafetyFilter
from app.ai.metrics import MetricsTracker

logger = logging.getLogger(__name__)

class AIGatewayService:
    def __init__(self, api_key: str | None = None, model: str | None = None):
        # Optional request-scoped BYOK provider. The key is held only by this
        # in-memory gateway instance and is never persisted or logged.
        self.provider = GeminiProvider(api_key=api_key, model=model)
        self.prompt_manager = PromptManager()
        self.memory_manager = MemoryManager()
        self.tool_registry = ToolRegistry()
        self.safety_filter = SafetyFilter()
        self.metrics = MetricsTracker()
        
        # Register tools
        from app.ai.tools.notifications import register_notification_tools
        register_notification_tools(self.tool_registry)

    def with_api_key(self, api_key: str, model: str | None = None) -> "AIGatewayService":
        """Create an isolated gateway for a single BYOK request."""
        return AIGatewayService(api_key=api_key, model=model)

    async def chat(self, session_id: str, user_input: str, system_prompt_name: str = "system_base", allowed_tools: List[str] = None, temperature: float = 0.7, tool_context: Any = None) -> str:
        start_time = time.time()
        
        # 1. Safety Filter Input
        safe_input = self.safety_filter.validate_input(user_input)
        
        # 2. Memory & Context
        await self.memory_manager.compress_context_if_needed(session_id)
        history = await self.memory_manager.get_history(session_id)
        
        # Add new user message to history
        user_msg = AIMessage(role="user", content=safe_input)
        history.append(user_msg)
        await self.memory_manager.add_message(session_id, user_msg)
        
        # 3. System Prompt
        system_content = self.prompt_manager.render(system_prompt_name)
        # Create a new list for the provider that includes the system prompt at the beginning
        provider_messages = [AIMessage(role="system", content=system_content)] + history
        
        # 4. Generate Response
        all_tools = self.tool_registry.get_all_tools()
        tools = [t for t in all_tools if t.name in allowed_tools] if allowed_tools is not None else all_tools
        
        try:
            response = await self.provider.generate_content(
                messages=provider_messages,
                tools=tools,
                temperature=temperature
            )
            
            # Handle Tool Calls
            if response.raw_response and response.raw_response.function_calls:
                import asyncio
                
                async def run_tool(fc):
                    start_t = time.time()
                    try:
                        result = await self.tool_registry.execute_tool(fc.name, fc.args, context=tool_context)
                        self.metrics.track_tool_call(fc.name, (time.time() - start_t) * 1000)
                        return AIMessage(role="tool", name=fc.name, content=result)
                    except Exception as e:
                        logger.error(f"Tool {fc.name} failed: {e}")
                        return AIMessage(role="tool", name=fc.name, content=f"Error: {e}")
                        
                # Execute all parallel tools
                tool_results = await asyncio.gather(*[run_tool(fc) for fc in response.raw_response.function_calls])
                
                # Append all tool messages to history
                provider_messages.extend(tool_results)
                
                # Re-prompt model with tool results
                response = await self.provider.generate_content(
                    messages=provider_messages,
                    tools=tools,
                    temperature=temperature
                )
            
            # 5. Output Validation
            safe_output = self.safety_filter.validate_output(response.content)
            
            # 6. Metrics & Persist
            latency = (time.time() - start_time) * 1000
            self.metrics.track(self.provider.default_model, response.tokens_used, latency)
            
            ai_msg = AIMessage(role="model", content=safe_output)
            await self.memory_manager.add_message(session_id, ai_msg)
            
            return safe_output
            
        except Exception as e:
            logger.error(f"AIGateway error: {str(e)}")
            error_msg = self.prompt_manager.render("error_recovery", error=str(e))
            return error_msg
            
    async def generate_json(
        self,
        prompt: str,
        temperature: float = 0.0,
        max_tokens: int = 2048,
        system_instruction: str | None = None,
    ) -> Dict[str, Any]:
        """Centralized structured generation for routing/RAG/specialized agents.

        Components should not call a provider's private SDK method directly; this
        keeps model governance, metrics, safety, and future routing in one boundary.
        Long assembled evidence prompts are validated at their user-input boundaries
        before assembly, while trusted internal system instructions are kept separate.
        """
        if not getattr(self.provider, "is_configured", True):
            raise FinPilotException(
                message="Structured AI generation is unavailable because GEMINI_API_KEY is not configured.",
                status_code=503,
            )

        start_time = time.time()
        safe_prompt = self.safety_filter.validate_input(prompt) if len(prompt) <= 4000 else prompt
        if types is None:
            raise FinPilotException(message="google-genai is unavailable", status_code=503)
        config = types.GenerateContentConfig(
            temperature=temperature,
            max_output_tokens=max_tokens,
            response_mime_type="application/json",
            system_instruction=system_instruction,
        )
        try:
            res = await asyncio.wait_for(
                self.provider._execute_generate(contents=[safe_prompt], config=config),
                timeout=30.0,
            )
            text = res.text if res and res.text else "{}"
            data = json.loads(text)
            latency = (time.time() - start_time) * 1000
            tokens = 0
            if res and getattr(res, "usage_metadata", None):
                tokens = getattr(res.usage_metadata, "total_token_count", 0) or 0
            self.metrics.track(self.provider.default_model, tokens, latency)
            return data
        except Exception as e:
            logger.error(f"AIGateway structured generation error: {e}")
            raise FinPilotException(message=f"Structured AI generation failed: {e}", status_code=502)

    async def chat_stream(self, session_id: str, user_input: str, system_prompt_name: str = "system_base", allowed_tools: List[str] = None, temperature: float = 0.7) -> AsyncGenerator[str, None]:
        safe_input = self.safety_filter.validate_input(user_input)
        
        await self.memory_manager.compress_context_if_needed(session_id)
        history = await self.memory_manager.get_history(session_id)
        
        user_msg = AIMessage(role="user", content=safe_input)
        history.append(user_msg)
        await self.memory_manager.add_message(session_id, user_msg)
        
        system_content = self.prompt_manager.render(system_prompt_name)
        provider_messages = [AIMessage(role="system", content=system_content)] + history
        
        all_tools = self.tool_registry.get_all_tools()
        tools = [t for t in all_tools if t.name in allowed_tools] if allowed_tools is not None else all_tools
        
        full_content = ""
        try:
            async for chunk in self.provider.generate_stream(messages=provider_messages, tools=tools, temperature=temperature):
                full_content += chunk
                yield chunk
                
            safe_output = self.safety_filter.validate_output(full_content)
            ai_msg = AIMessage(role="model", content=safe_output)
            await self.memory_manager.add_message(session_id, ai_msg)
            
        except Exception as e:
            logger.error(f"AIGateway stream error: {str(e)}")
            error_msg = self.prompt_manager.render("error_recovery", error=str(e))
            yield error_msg

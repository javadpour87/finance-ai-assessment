import logging
from typing import List
from app.ai.gateway import AIGatewayService

logger = logging.getLogger(__name__)

class EmbedderInterface:
    async def embed_text(self, text: str) -> List[float]:
        raise NotImplementedError
        
    async def embed_batch(self, texts: List[str]) -> List[List[float]]:
        raise NotImplementedError

class GeminiEmbedder(EmbedderInterface):
    """
    Implementation of the Embedder using the Gemini API.
    """
    def __init__(self, gateway: AIGatewayService):
        self.gateway = gateway
        self.model = "text-embedding-004"
        
    async def embed_text(self, text: str) -> List[float]:
        provider = self.gateway.provider
        # No-key assessment/local runs intentionally use the deterministic
        # evidence-only strategy fallback. Avoid invoking a missing SDK client
        # (and avoid noisy error logs) while still allowing keyword retrieval.
        if not getattr(provider, "is_configured", False) or provider.client is None:
            return [0.0] * 768
        try:
            result = await provider.client.aio.models.embed_content(
                model=self.model,
                contents=text
            )
            return result.embeddings[0].values
        except Exception as e:
            logger.warning("Embedding unavailable; continuing without semantic signal: %s", e)
            return [0.0] * 768

    async def embed_batch(self, texts: List[str]) -> List[List[float]]:
        embeddings = []
        for text in texts:
            # For a real implementation, we would batch this call if the API supports it.
            # Using sequential for simplicity and robustness against rate limits here.
            embeddings.append(await self.embed_text(text))
        return embeddings

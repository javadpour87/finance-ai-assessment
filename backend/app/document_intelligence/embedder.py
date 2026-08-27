import logging
import hashlib
import math
import re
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
        
    @staticmethod
    def _local_hash_embedding(text: str, dims: int = 768) -> List[float]:
        """Deterministic offline feature-hash embedding for the assessment demo.

        Production remains configured for Gemini embeddings. This fallback gives
        the no-key demo a real vector-search leg instead of a zero vector, while
        remaining dependency-free and reproducible.
        """
        vector = [0.0] * dims
        for token in re.findall(r"[a-z0-9][a-z0-9.\-]+", text.lower()):
            digest = hashlib.blake2b(token.encode("utf-8"), digest_size=8).digest()
            idx = int.from_bytes(digest, "big") % dims
            vector[idx] += 1.0
        norm = math.sqrt(sum(v * v for v in vector))
        return [v / norm for v in vector] if norm else vector

    async def embed_text(self, text: str) -> List[float]:
        provider = self.gateway.provider
        if not getattr(provider, "is_configured", False) or provider.client is None:
            return self._local_hash_embedding(text)
        try:
            result = await provider.client.aio.models.embed_content(
                model=self.model,
                contents=text
            )
            return result.embeddings[0].values
        except Exception as e:
            logger.warning("Embedding unavailable; continuing without semantic signal: %s", e)
            return self._local_hash_embedding(text)

    async def embed_batch(self, texts: List[str]) -> List[List[float]]:
        embeddings = []
        for text in texts:
            # For a real implementation, we would batch this call if the API supports it.
            # Using sequential for simplicity and robustness against rate limits here.
            embeddings.append(await self.embed_text(text))
        return embeddings

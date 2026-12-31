import json
import hashlib
import time
from typing import Optional, Tuple
import structlog

from app.providers.base import CompletionRequest, CompletionResponse
from app.db.redis import redis_manager

logger = structlog.get_logger()

class ExactCache:
    def __init__(self, default_ttl_seconds: int = 3600):
        self.default_ttl = default_ttl_seconds
        self.prefix = "llm_cache:exact"

    def _generate_cache_key(self, request: CompletionRequest) -> str:
        canonical_dict = {
            "model": request.model,
            "messages": [{"role": m.role, "content": m.content.strip()} for m in request.messages],
            "temperature": round(request.temperature, 2) if request.temperature else 0.7,
            "max_tokens": request.max_tokens,
            "top_p": request.top_p or 1.0
        }
        serialized = json.dumps(canonical_dict, sort_keys=True)
        digest = hashlib.sha256(serialized.encode("utf-8")).hexdigest()
        return f"{self.prefix}:{digest}"

    async def get(self, request: CompletionRequest) -> Tuple[Optional[CompletionResponse], int]:
        start_time = time.perf_counter()
        client = await redis_manager.get_client()
        if not client:
            return None, 0

        cache_key = self._generate_cache_key(request)
        try:
            cached_data = await client.get(cache_key)
            latency_ms = int((time.perf_counter() - start_time) * 1000)
            
            if cached_data:
                parsed = json.loads(cached_data)
                response = CompletionResponse(**parsed)
                logger.info("cache_hit", key=cache_key, lookup_ms=latency_ms, model=request.model)
                return response, latency_ms
                
        except Exception as e:
            logger.warn("cache_read_error", error=str(e), key=cache_key)

        latency_ms = int((time.perf_counter() - start_time) * 1000)
        return None, latency_ms

    async def set(self, request: CompletionRequest, response: CompletionResponse, ttl_seconds: Optional[int] = None) -> bool:
        client = await redis_manager.get_client()
        if not client:
            return False

        cache_key = self._generate_cache_key(request)
        ttl = ttl_seconds or self.default_ttl

        try:
            payload = response.model_dump()
            await client.set(cache_key, json.dumps(payload), ex=ttl)
            logger.info("cache_stored", key=cache_key, ttl=ttl, model=request.model)
            return True
        except Exception as e:
            logger.warn("cache_write_error", error=str(e), key=cache_key)
            return False

exact_cache = ExactCache()

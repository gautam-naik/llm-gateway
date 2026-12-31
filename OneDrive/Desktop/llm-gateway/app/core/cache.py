import hashlib
import json
from typing import Optional
from app.models.schemas import ChatCompletionRequest
from app.db.redis import redis_client

class PromptCache:
    def __init__(self, default_ttl: int = 3600):
        self.default_ttl = default_ttl

    def _generate_key(self, request: ChatCompletionRequest) -> str:
        cache_payload = {
            "model": request.model,
            "messages": [m.model_dump() for m in request.messages],
            "temperature": request.temperature
        }
        serialized = json.dumps(cache_payload, sort_keys=True)
        digest = hashlib.sha256(serialized.encode("utf-8")).hexdigest()
        return f"llm_cache:{request.model}:{digest}"

    async def get(self, request: ChatCompletionRequest) -> Optional[dict]:
        if not redis_client:
            return None
        try:
            key = self._generate_key(request)
            data = await redis_client.get(key)
            if data:
                return json.loads(data)
        except Exception as e:
            print(f"[CACHE] Redis get error: {e}")
        return None

    async def set(self, request: ChatCompletionRequest, response_data: dict, ttl: Optional[int] = None) -> None:
        if not redis_client:
            return
        try:
            key = self._generate_key(request)
            ttl_val = ttl or self.default_ttl
            await redis_client.set(key, json.dumps(response_data), ex=ttl_val)
        except Exception as e:
            print(f"[CACHE] Redis set error: {e}")

cache = PromptCache()

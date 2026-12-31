import time
import httpx
from typing import List, AsyncGenerator
from app.providers.base import BaseProvider, CompletionRequest, CompletionResponse

class GeminiProvider(BaseProvider):
    """
    Adapter for secondary provider models via OpenRouter API with SSE streaming.
    """

    DEFAULT_MODEL_MAP = {
        "gemini-2.0-flash": "nvidia/nemotron-3.5-lightning:free",
        "gemini-1.5-flash": "liquid/lfm-3-1.7b:free",
    }

    def __init__(self, api_key: str):
        self.api_key = api_key
        self.base_url = "https://openrouter.ai/api/v1"
        self.client = httpx.AsyncClient(
            base_url=self.base_url,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json",
                "HTTP-Referer": "http://localhost:8000",
                "X-Title": "LLM Gateway Project"
            },
            timeout=60.0
        )

    def provider_name(self) -> str:
        return "gemini"

    def list_models(self) -> List[str]:
        return [f"gemini/{alias}" for alias in self.DEFAULT_MODEL_MAP.keys()]

    def map_model(self, model_alias: str) -> str:
        clean_alias = model_alias.replace("gemini/", "")
        return self.DEFAULT_MODEL_MAP.get(clean_alias, clean_alias)

    async def generate(self, request: CompletionRequest) -> CompletionResponse:
        start_time = time.perf_counter()
        target_model = self.map_model(request.model)
        tokens = request.max_tokens if request.max_tokens and request.max_tokens > 50 else 150

        payload = {
            "model": target_model,
            "messages": [msg.model_dump() for msg in request.messages],
            "temperature": request.temperature,
            "max_tokens": tokens,
            "stream": False,
        }

        response = await self.client.post("/chat/completions", json=payload)
        latency_ms = int((time.perf_counter() - start_time) * 1000)

        if response.status_code != 200:
            raise Exception(f"OpenRouter/Gemini Error [{response.status_code}]: {response.text}")

        data = response.json()
        raw_usage = data.get("usage", {})
        choices = data.get("choices", [])

        for choice in choices:
            msg = choice.get("message", {})
            if not msg.get("content") and msg.get("reasoning"):
                msg["content"] = msg.get("reasoning")

        return CompletionResponse(
            id=data.get("id", f"chatcmpl-gemini-{int(time.time())}"),
            created=data.get("created", int(time.time())),
            model=f"gemini/{target_model}",
            choices=choices,
            usage={
                "prompt_tokens": raw_usage.get("prompt_tokens", 0),
                "completion_tokens": raw_usage.get("completion_tokens", 0),
                "total_tokens": raw_usage.get("total_tokens", 0)
            },
            provider="gemini (via OpenRouter)",
            latency_ms=latency_ms,
            cost_usd=0.0
        )

    async def stream(self, request: CompletionRequest) -> AsyncGenerator[str, None]:
        target_model = self.map_model(request.model)
        tokens = request.max_tokens if request.max_tokens and request.max_tokens > 50 else 150

        payload = {
            "model": target_model,
            "messages": [msg.model_dump() for msg in request.messages],
            "temperature": request.temperature,
            "max_tokens": tokens,
            "stream": True
        }

        async with self.client.stream("POST", "/chat/completions", json=payload) as response:
            if response.status_code != 200:
                err_body = await response.aread()
                raise Exception(f"OpenRouter Streaming Error [{response.status_code}]: {err_body.decode('utf-8')}")

            async for line in response.aiter_lines():
                if line:
                    yield f"{line}\n\n"

    async def health_check(self) -> bool:
        try:
            res = await self.client.get("/auth/key")
            return res.status_code == 200
        except Exception:
            return False

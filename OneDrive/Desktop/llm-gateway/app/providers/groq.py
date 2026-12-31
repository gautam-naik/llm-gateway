import time
import httpx
from typing import List, AsyncGenerator
from app.providers.base import BaseProvider, CompletionRequest, CompletionResponse

class GroqProvider(BaseProvider):
    """
    Adapter for Groq LPU inference cloud supporting both standard and SSE streaming.
    """

    DEFAULT_MODEL_MAP = {
        "openai/gpt-oss-20b": "openai/gpt-oss-20b",
        "qwen/qwen3.8-27b": "qwen/qwen3.8-27b",
        "openai/gpt-oss-120b": "openai/gpt-oss-120b"
    }

    def __init__(self, api_key: str):
        self.api_key = api_key
        self.base_url = "https://api.groq.com/openai/v1"
        self.client = httpx.AsyncClient(
            base_url=self.base_url,
            headers={
                "Authorization": f"Bearer {self.api_key}",
                "Content-Type": "application/json"
            },
            timeout=60.0
        )

    def provider_name(self) -> str:
        return "groq"

    def list_models(self) -> List[str]:
        return [f"groq/{alias}" for alias in self.DEFAULT_MODEL_MAP.keys()]

    def map_model(self, model_alias: str) -> str:
        clean_alias = model_alias.replace("groq/", "")
        return self.DEFAULT_MODEL_MAP.get(clean_alias, clean_alias)

    async def generate(self, request: CompletionRequest) -> CompletionResponse:
        start_time = time.perf_counter()
        target_model = self.map_model(request.model)

        payload = {
            "model": target_model,
            "messages": [msg.model_dump() for msg in request.messages],
            "temperature": request.temperature,
            "max_tokens": request.max_tokens,
            "top_p": request.top_p,
            "stream": False
        }

        response = await self.client.post("/chat/completions", json=payload)
        latency_ms = int((time.perf_counter() - start_time) * 1000)

        if response.status_code != 200:
            raise Exception(f"Groq API Error [{response.status_code}]: {response.text}")

        data = response.json()
        raw_usage = data.get("usage", {})

        return CompletionResponse(
            id=data.get("id", f"chatcmpl-groq-{int(time.time())}"),
            created=data.get("created", int(time.time())),
            model=f"groq/{target_model}",
            choices=data.get("choices", []),
            usage={
                "prompt_tokens": raw_usage.get("prompt_tokens", 0),
                "completion_tokens": raw_usage.get("completion_tokens", 0),
                "total_tokens": raw_usage.get("total_tokens", 0)
            },
            provider="groq",
            latency_ms=latency_ms,
            cost_usd=0.0
        )

    async def stream(self, request: CompletionRequest) -> AsyncGenerator[str, None]:
        """
        Yields Server-Sent Event (SSE) chunks directly from upstream Groq LPUs.
        """
        target_model = self.map_model(request.model)
        payload = {
            "model": target_model,
            "messages": [msg.model_dump() for msg in request.messages],
            "temperature": request.temperature,
            "max_tokens": request.max_tokens,
            "top_p": request.top_p,
            "stream": True
        }

        async with self.client.stream("POST", "/chat/completions", json=payload) as response:
            if response.status_code != 200:
                err_body = await response.aread()
                raise Exception(f"Groq Streaming Error [{response.status_code}]: {err_body.decode('utf-8')}")

            async for line in response.aiter_lines():
                if line:
                    yield f"{line}\n\n"

    async def health_check(self) -> bool:
        try:
            req = CompletionRequest(
                model="openai/gpt-oss-20b",
                messages=[{"role": "user", "content": "ping"}],
                max_tokens=2
            )
            res = await self.generate(req)
            return bool(res.choices)
        except Exception:
            return False

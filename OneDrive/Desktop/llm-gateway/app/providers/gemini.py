import httpx
from typing import AsyncGenerator
from app.models.schemas import ChatCompletionRequest, ChatCompletionResponse
from app.providers.base import BaseProvider

class GeminiProvider(BaseProvider):
    def __init__(self, api_key: str):
        self.api_key = api_key
        self.base_url = "https://openrouter.ai/api/v1/chat/completions"

    @property
    def provider_name(self) -> str:
        return "gemini"

    def _map_model(self, model: str) -> str:
        if "gemini" in model.lower() or "llama" in model.lower():
            return "nvidia/nemotron-3.5-lightning:free"
        return model

    async def complete(self, request: ChatCompletionRequest) -> ChatCompletionResponse:
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
        payload = request.model_dump(exclude_none=True)
        payload["model"] = self._map_model(request.model)
        payload["stream"] = False

        async with httpx.AsyncClient(timeout=30.0) as client:
            resp = await client.post(self.base_url, headers=headers, json=payload)
            resp.raise_for_status()
            data = resp.json()
            for choice in data.get("choices", []):
                msg = choice.get("message", {})
                if not msg.get("content") and msg.get("reasoning"):
                    msg["content"] = msg["reasoning"]
            return ChatCompletionResponse(**data)

    async def stream(self, request: ChatCompletionRequest) -> AsyncGenerator[str, None]:
        headers = {
            "Authorization": f"Bearer {self.api_key}",
            "Content-Type": "application/json"
        }
        payload = request.model_dump(exclude_none=True)
        payload["model"] = self._map_model(request.model)
        payload["stream"] = True

        async with httpx.AsyncClient(timeout=30.0) as client:
            async with client.stream("POST", self.base_url, headers=headers, json=payload) as response:
                response.raise_for_status()
                async for line in response.aiter_lines():
                    if line:
                        yield f"{line}\n\n"

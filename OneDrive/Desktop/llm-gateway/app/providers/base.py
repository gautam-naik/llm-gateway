from abc import ABC, abstractmethod
from typing import List, Dict, Any, Optional
from pydantic import BaseModel

class Message(BaseModel):
    role: str
    content: str

class CompletionRequest(BaseModel):
    model: str
    messages: List[Message]
    temperature: Optional[float] = 0.7
    max_tokens: Optional[int] = 1000
    top_p: Optional[float] = 1.0
    stream: Optional[bool] = False

class CompletionResponse(BaseModel):
    id: str
    created: int
    model: str
    choices: List[Dict[str, Any]]
    usage: Dict[str, int]
    provider: str
    latency_ms: int
    cost_usd: float = 0.0

class BaseProvider(ABC):
    @abstractmethod
    def provider_name(self) -> str:
        """Return the unique string identifier for this provider (e.g., 'groq', 'gemini')."""
        pass

    @abstractmethod
    def list_models(self) -> List[str]:
        """Return list of supported models with provider prefix."""
        pass

    @abstractmethod
    def map_model(self, model_alias: str) -> str:
        """Map generic or prefixed model names to provider's native model name."""
        pass

    @abstractmethod
    async def generate(self, request: CompletionRequest) -> CompletionResponse:
        """Execute non-streaming chat completion."""
        pass

    @abstractmethod
    async def stream(self, request: CompletionRequest):
        """Execute streaming chat completion."""
        pass

    @abstractmethod
    async def health_check(self) -> bool:
        """Check provider health/connectivity."""
        pass
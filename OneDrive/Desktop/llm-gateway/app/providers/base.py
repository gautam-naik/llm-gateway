from abc import ABC, abstractmethod
from typing import AsyncGenerator
from app.models.schemas import ChatCompletionRequest, ChatCompletionResponse

class BaseProvider(ABC):
    @property
    @abstractmethod
    def provider_name(self) -> str:
        pass

    @abstractmethod
    async def complete(self, request: ChatCompletionRequest) -> ChatCompletionResponse:
        pass

    @abstractmethod
    async def stream(self, request: ChatCompletionRequest) -> AsyncGenerator[str, None]:
        pass

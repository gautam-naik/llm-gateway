import structlog
from typing import Dict, List, Optional
from app.providers.base import BaseProvider

logger = structlog.get_logger()

class ProviderRegistry:
    """
    Central Factory & Service Registry for multi-provider routing.
    Parses prefix (e.g., 'groq/...' or 'gemini/...') to route requests dynamically.
    """

    def __init__(self):
        self._providers: Dict[str, BaseProvider] = {}

    def register(self, provider: BaseProvider) -> None:
        name = provider.provider_name()
        self._providers[name] = provider
        logger.info("provider_registered", provider=name, models=provider.list_models())

    def get_provider(self, name: str) -> Optional[BaseProvider]:
        return self._providers.get(name)

    def resolve_provider_for_model(self, model_string: str) -> BaseProvider:
        prefix = model_string.split("/")[0] if "/" in model_string else ""

        if prefix in self._providers:
            return self._providers[prefix]

        for name, provider in self._providers.items():
            if model_string in provider.list_models():
                return provider

        if self._providers:
            fallback = list(self._providers.keys())[0]
            logger.warn("provider_resolution_fallback", requested_model=model_string, fallback_provider=fallback)
            return self._providers[fallback]

        raise ValueError(f"No active provider available for model '{model_string}'")

    def list_all_models(self) -> List[str]:
        models = []
        for provider in self._providers.values():
            models.extend(provider.list_models())
        return models

    async def health_check_all(self) -> Dict[str, str]:
        results = {}
        for name, provider in self._providers.items():
            is_healthy = await provider.health_check()
            results[name] = "online" if is_healthy else "degraded"
        return results
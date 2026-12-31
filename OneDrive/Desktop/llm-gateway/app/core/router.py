import time
from typing import Dict, Any, Tuple
import structlog

from app.providers.base import CompletionRequest, CompletionResponse, BaseProvider
from app.providers.registry import ProviderRegistry
from app.core.circuit_breaker import CircuitBreaker, CircuitState

logger = structlog.get_logger()

class FailoverRouter:
    """
    Intelligent Request Router equipped with:
    - Dynamic Prefix Resolution
    - Per-Provider Circuit Breakers
    - Automatic Downstream Failover with Parameter Sanitization
    - Telemetry Injection
    """

    FALLBACK_MAP = {
        "groq": "gemini",
        "gemini": "groq",
    }

    MODEL_FALLBACK = {
        "groq/openai/gpt-oss-20b": "gemini/gemini-2.0-flash",
        "gemini/gemini-2.0-flash": "groq/openai/gpt-oss-20b",
    }

    def __init__(self, registry: ProviderRegistry):
        self.registry = registry
        self.circuit_breakers: Dict[str, CircuitBreaker] = {}

    def _get_circuit_breaker(self, provider_name: str) -> CircuitBreaker:
        if provider_name not in self.circuit_breakers:
            self.circuit_breakers[provider_name] = CircuitBreaker(provider_name=provider_name)
        return self.circuit_breakers[provider_name]

    async def execute_with_failover(
        self, 
        request: CompletionRequest,
        force_fail_primary: bool = False
    ) -> Tuple[CompletionResponse, Dict[str, Any]]:
        """
        Executes completion request with automatic circuit breaking and failover.
        """
        primary_provider = self.registry.resolve_provider_for_model(request.model)
        primary_name = primary_provider.provider_name()
        primary_cb = self._get_circuit_breaker(primary_name)

        failover_meta = {
            "failover_occurred": False,
            "primary_provider": primary_name,
            "attempts": 0,
            "circuit_state": primary_cb.state.value,
        }

        # 1. Attempt Primary Provider
        if primary_cb.allow_request() and not force_fail_primary:
            try:
                failover_meta["attempts"] += 1
                logger.info("attempting_primary_provider", provider=primary_name, model=request.model)
                response = await primary_provider.generate(request)
                primary_cb.record_success()
                return response, failover_meta
            except Exception as e:
                primary_cb.record_failure(str(e))
                logger.warn("primary_provider_failed", provider=primary_name, error=str(e))
                failover_meta["primary_error"] = str(e)
        else:
            reason = "Simulated outage (Chaos Test)" if force_fail_primary else f"Circuit for {primary_name} is OPEN"
            logger.warn("primary_bypassed", provider=primary_name, reason=reason)
            failover_meta["primary_error"] = reason

        # 2. Primary failed or circuit open -> Execute Failover!
        fallback_name = self.FALLBACK_MAP.get(primary_name)
        fallback_provider = self.registry.get_provider(fallback_name)

        if not fallback_provider:
            raise Exception(f"Primary provider '{primary_name}' failed and no fallback is registered.")

        fallback_cb = self._get_circuit_breaker(fallback_name)
        if not fallback_cb.allow_request():
            raise Exception(f"Both primary ({primary_name}) and fallback ({fallback_name}) circuits are OPEN!")

        # Translate model and sanitize temperature to safe range (0.7)
        fallback_model = self.MODEL_FALLBACK.get(request.model, fallback_provider.list_models()[0])
        safe_temperature = 0.7 if (request.temperature and request.temperature > 2.0) else request.temperature

        fallback_request = CompletionRequest(
            model=fallback_model,
            messages=request.messages,
            temperature=safe_temperature,
            max_tokens=request.max_tokens,
            top_p=request.top_p,
            stream=False
        )

        logger.info(
            "executing_failover",
            from_provider=primary_name,
            to_provider=fallback_name,
            original_model=request.model,
            fallback_model=fallback_model
        )

        failover_meta["failover_occurred"] = True
        failover_meta["fallback_provider"] = fallback_name
        failover_meta["fallback_model"] = fallback_model
        failover_meta["attempts"] += 1

        try:
            response = await fallback_provider.generate(fallback_request)
            fallback_cb.record_success()
            return response, failover_meta
        except Exception as fallback_err:
            fallback_cb.record_failure(str(fallback_err))
            raise Exception(f"All providers failed! Primary: {failover_meta.get('primary_error')} | Fallback: {fallback_err}")

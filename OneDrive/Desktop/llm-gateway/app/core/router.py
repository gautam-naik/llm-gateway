import os
from typing import AsyncGenerator
from dotenv import load_dotenv
from fastapi import HTTPException

from app.models.schemas import ChatCompletionRequest, ChatCompletionResponse
from app.providers.groq import GroqProvider
from app.providers.gemini import GeminiProvider
from app.core.circuit_breaker import CircuitBreaker, CircuitBreakerOpenException

load_dotenv()

class FailoverRouter:
    def __init__(self):
        groq_key = os.getenv("GROQ_API_KEY", "")
        gemini_key = os.getenv("GEMINI_API_KEY", "")
        
        self.groq_provider = GroqProvider(api_key=groq_key)
        self.gemini_provider = GeminiProvider(api_key=gemini_key)
        
        self.circuit_breakers = {
            "groq": CircuitBreaker("groq", failure_threshold=3, recovery_timeout=30),
            "gemini": CircuitBreaker("gemini", failure_threshold=3, recovery_timeout=30)
        }

    async def route_with_failover(self, request: ChatCompletionRequest, simulate_outage: bool = False):
        model_name = request.model.lower()
        
        if "gemini" in model_name or "nvidia" in model_name or "liquid" in model_name:
            primary_name, primary_cb, primary_prov = "gemini", self.circuit_breakers["gemini"], self.gemini_provider
            backup_name, backup_cb, backup_prov = "groq", self.circuit_breakers["groq"], self.groq_provider
        else:
            primary_name, primary_cb, primary_prov = "groq", self.circuit_breakers["groq"], self.groq_provider
            backup_name, backup_cb, backup_prov = "gemini", self.circuit_breakers["gemini"], self.gemini_provider

        failover_occurred = False

        try:
            if simulate_outage:
                raise Exception("Chaos simulation: Primary provider forced failure")

            response = await primary_cb.call(primary_prov.complete, request)
            return response, primary_name, failover_occurred

        except Exception as primary_error:
            print(f"[FAILOVER TRIGGERED] Primary {primary_name} failed: {primary_error}. Routing to backup {backup_name}...")
            failover_occurred = True

            try:
                response = await backup_cb.call(backup_prov.complete, request)
                return response, backup_name, failover_occurred
            except Exception as backup_error:
                raise HTTPException(
                    status_code=503,
                    detail=f"All upstream LLM providers unavailable. Primary error: {str(primary_error)} | Backup error: {str(backup_error)}"
                )

    async def stream_with_failover(self, request: ChatCompletionRequest) -> AsyncGenerator[str, None]:
        model_name = request.model.lower()
        if "gemini" in model_name or "nvidia" in model_name or "liquid" in model_name:
            provider = self.gemini_provider
        else:
            provider = self.groq_provider

        async for chunk in provider.stream(request):
            yield chunk

router = FailoverRouter()
failover_router = router

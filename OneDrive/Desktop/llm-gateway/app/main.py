import os
import time
from fastapi import FastAPI, Depends, HTTPException, Header, status
from dotenv import load_dotenv
import structlog

from app.providers.base import CompletionRequest
from app.providers.groq import GroqProvider
from app.providers.gemini import GeminiProvider
from app.providers.registry import ProviderRegistry
from app.core.router import FailoverRouter
from app.db.redis import redis_manager

load_dotenv()
logger = structlog.get_logger()

GATEWAY_API_KEY = os.getenv("GATEWAY_API_KEY", "my-secret-password-210206")
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")

app = FastAPI(
    title="Multi-Provider LLM Gateway",
    version="1.0.0",
    description="Production-grade, OpenAI-compatible Gateway with Redis Caching, Failover & Circuit Breakers"
)

registry = ProviderRegistry()
router = FailoverRouter(registry=registry)

@app.on_event("startup")
async def startup_event():
    if GROQ_API_KEY:
        registry.register(GroqProvider(api_key=GROQ_API_KEY))
    if GEMINI_API_KEY:
        registry.register(GeminiProvider(api_key=GEMINI_API_KEY))
    await redis_manager.get_client()

@app.on_event("shutdown")
async def shutdown_event():
    await redis_manager.close()

async def verify_api_key(authorization: str = Header(None)):
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid Bearer token"
        )
    token = authorization.split(" ")[1]
    if token != GATEWAY_API_KEY:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Invalid Gateway API Key"
        )
    return token

@app.get("/health")
async def health_check():
    provider_status = await registry.health_check_all()
    circuit_states = {
        name: router._get_circuit_breaker(name).state.value
        for name in registry._providers.keys()
    }
    redis_client = await redis_manager.get_client()
    redis_status = "online" if redis_client else "offline"

    overall = "healthy" if any(s == "online" for s in provider_status.values()) else "unhealthy"
    return {
        "status": overall,
        "providers": provider_status,
        "circuits": circuit_states,
        "cache": {"redis": redis_status}
    }

@app.get("/v1/models")
async def list_models(token: str = Depends(verify_api_key)):
    models = registry.list_all_models()
    return {
        "object": "list",
        "data": [{"id": m, "object": "model", "created": int(time.time()), "owned_by": m.split("/")[0]} for m in models]
    }

@app.post("/v1/chat/completions")
async def chat_completions(
    request: CompletionRequest,
    token: str = Depends(verify_api_key),
    x_simulate_outage: bool = Header(False),
    x_bypass_cache: bool = Header(False)
):
    try:
        response, routing_meta = await router.execute_with_failover(
            request=request,
            force_fail_primary=x_simulate_outage,
            bypass_cache=x_bypass_cache
        )
        
        response_dict = response.model_dump()
        response_dict["_gateway_telemetry"] = {
            "provider": response.provider,
            "latency_ms": response.latency_ms,
            "cost_usd": response.cost_usd,
            "routing": routing_meta
        }
        return response_dict
        
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error("gateway_request_failed", error=str(e), model=request.model)
        raise HTTPException(status_code=500, detail=str(e))

import os
import time
from fastapi import FastAPI, Depends, HTTPException, Header, Response, status
from fastapi.responses import JSONResponse, StreamingResponse
from dotenv import load_dotenv
import structlog

from app.providers.base import CompletionRequest
from app.providers.groq import GroqProvider
from app.providers.gemini import GeminiProvider
from app.providers.registry import ProviderRegistry
from app.core.router import FailoverRouter
from app.db.redis import redis_manager
from app.ratelimit.redis_limiter import rate_limiter, RateLimitExceeded

load_dotenv()
logger = structlog.get_logger()

GATEWAY_API_KEY = os.getenv("GATEWAY_API_KEY", "my-secret-password-210206")
GROQ_API_KEY = os.getenv("GROQ_API_KEY", "")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")

app = FastAPI(
    title="Multi-Provider LLM Gateway",
    version="1.0.0",
    description="Production-grade, OpenAI-compatible Gateway with Real-Time SSE Streaming"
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

async def verify_api_key(authorization: str = Header(None)) -> str:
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
        "cache": {"redis": redis_status},
        "ratelimit": {"engine": "redis_sliding_window", "status": redis_status}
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
    response: Response,
    token: str = Depends(verify_api_key),
    x_simulate_outage: bool = Header(False),
    x_bypass_cache: bool = Header(False),
    x_custom_rpm_limit: int = Header(20)
):
    # 1. Distributed Rate Limiter
    try:
        rate_meta = await rate_limiter.check_rate_limit(
            identifier=token,
            limit_rpm=x_custom_rpm_limit
        )
        response.headers["X-RateLimit-Limit-Requests"] = str(rate_meta["limit"])
        response.headers["X-RateLimit-Remaining-Requests"] = str(rate_meta["remaining"])
        response.headers["X-RateLimit-Reset-Requests"] = str(rate_meta["reset_seconds"])
    except RateLimitExceeded as rle:
        return JSONResponse(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            headers={"Retry-After": str(rle.reset_seconds)},
            content={
                "error": {
                    "message": f"Rate limit reached for API key. Limit: {rle.limit} req/min.",
                    "type": "rate_limit_exceeded",
                    "code": 429
                }
            }
        )

    # 2. Server-Sent Events (SSE) Streaming Branch
    if request.stream:
        logger.info("handling_streaming_request", model=request.model)
        return StreamingResponse(
            router.stream_with_failover(
                request=request,
                force_fail_primary=x_simulate_outage
            ),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no" # Prevents proxy buffering (crucial for Nginx/Cloud Run)
            }
        )

    # 3. Non-Streaming Standard Branch
    try:
        completion_response, routing_meta = await router.execute_with_failover(
            request=request,
            force_fail_primary=x_simulate_outage,
            bypass_cache=x_bypass_cache
        )
        
        response_dict = completion_response.model_dump()
        response_dict["_gateway_telemetry"] = {
            "provider": completion_response.provider,
            "latency_ms": completion_response.latency_ms,
            "cost_usd": completion_response.cost_usd,
            "routing": routing_meta
        }
        return response_dict
        
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        logger.error("gateway_request_failed", error=str(e), model=request.model)
        raise HTTPException(status_code=500, detail=str(e))

import time
import json
from fastapi import FastAPI, Depends, Request, HTTPException, status, BackgroundTasks
from fastapi.responses import StreamingResponse
from sqlalchemy import select, desc
from sqlalchemy.ext.asyncio import AsyncSession

from app.models.schemas import ChatCompletionRequest, ChatCompletionResponse
from app.models.db_models import Tenant, UsageLedger
from app.core.router import router
from app.core.cache import cache
from app.core.ratelimit import rate_limiter
from app.core.auth import verify_tenant
from app.core.cost import calculate_cost
from app.db.postgres import get_db, AsyncSessionLocal

app = FastAPI(
    title="Enterprise Multi-Provider LLM Gateway",
    version="2.0.0",
    description="High-performance, multi-tenant OpenAI-compatible LLM proxy."
)

async def record_usage_in_db(
    tenant_id: str,
    model: str,
    provider: str,
    prompt_tokens: int,
    completion_tokens: int,
    total_tokens: int,
    cost_usd: float,
    latency_ms: float,
    is_cached: bool
):
    """Background task to record ledger and increment tenant spend asynchronously."""
    async with AsyncSessionLocal() as session:
        try:
            # 1. Insert Usage Ledger Row
            ledger_entry = UsageLedger(
                tenant_id=tenant_id,
                model=model,
                provider=provider,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                total_tokens=total_tokens,
                cost_usd=cost_usd,
                latency_ms=latency_ms,
                is_cached=is_cached
            )
            session.add(ledger_entry)

            # 2. Increment Tenant Current Spend
            if tenant_id != "admin_master":
                result = await session.execute(select(Tenant).where(Tenant.id == tenant_id))
                tenant = result.scalar_one_or_none()
                if tenant:
                    tenant.current_spend_usd = round(tenant.current_spend_usd + cost_usd, 6)

            await session.commit()
        except Exception as e:
            print(f"Error logging usage ledger: {e}")

@app.get("/health")
async def health_check():
    return {
        "status": "healthy",
        "gateway": "Multi-Provider LLM Gateway",
        "supported_providers": ["groq", "gemini"]
    }

@app.get("/v1/tenant/usage")
async def get_tenant_usage(
    tenant: Tenant = Depends(verify_tenant),
    db: AsyncSession = Depends(get_db)
):
    """Returns current balance, budget, and recent transaction history for the authenticated tenant."""
    result = await db.execute(
        select(UsageLedger)
        .where(UsageLedger.tenant_id == tenant.id)
        .order_by(desc(UsageLedger.timestamp))
        .limit(10)
    )
    history = result.scalars().all()

    return {
        "tenant_id": tenant.id,
        "tenant_name": tenant.name,
        "tier": tenant.tier,
        "monthly_budget_usd": tenant.monthly_budget_usd,
        "current_spend_usd": tenant.current_spend_usd,
        "remaining_budget_usd": max(0.0, tenant.monthly_budget_usd - tenant.current_spend_usd),
        "recent_transactions": [
            {
                "id": h.id,
                "model": h.model,
                "provider": h.provider,
                "total_tokens": h.total_tokens,
                "cost_usd": h.cost_usd,
                "latency_ms": h.latency_ms,
                "is_cached": h.is_cached,
                "timestamp": h.timestamp.isoformat()
            }
            for h in history
        ]
    }

@app.post("/v1/chat/completions", response_model=ChatCompletionResponse)
async def chat_completions(
    request: ChatCompletionRequest,
    http_request: Request,
    background_tasks: BackgroundTasks,
    tenant: Tenant = Depends(verify_tenant)
):
    start_time = time.perf_counter()

    # 1. Rate Limiter (Keyed per tenant)
    rate_info = await rate_limiter.is_rate_limited(tenant.id)
    if rate_info["is_limited"]:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Rate limit exceeded. Too many requests.",
            headers={
                "x-ratelimit-limit-requests": str(rate_info["limit"]),
                "x-ratelimit-remaining-requests": "0",
                "x-ratelimit-reset-requests": f"{rate_info['reset_seconds']}s",
                "Retry-After": str(rate_info["reset_seconds"])
            }
        )

    # 2. Handle SSE Streaming
    if request.stream:
        return StreamingResponse(
            router.stream_with_failover(request),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
                "x-tenant-id": tenant.id
            }
        )

    # 3. Exact Redis Cache Check
    cached_response = await cache.get(request)
    if cached_response is not None:
        latency_ms = round((time.perf_counter() - start_time) * 1000, 2)
        cached_response["usage"]["prompt_tokens"] = 0
        cached_response["usage"]["completion_tokens"] = 0
        cached_response["usage"]["total_tokens"] = 0

        # Background Log Cache Hit ($0.00 cost)
        background_tasks.add_task(
            record_usage_in_db,
            tenant_id=tenant.id,
            model=request.model,
            provider="cache",
            prompt_tokens=0,
            completion_tokens=0,
            total_tokens=0,
            cost_usd=0.0,
            latency_ms=latency_ms,
            is_cached=True
        )

        return ChatCompletionResponse(**cached_response)

    # 4. Route with Automatic Circuit Breaker & Failover
    chaos_outage = http_request.headers.get("x-simulate-outage", "false").lower() == "true"
    response, used_provider, failover_occurred = await router.route_with_failover(
        request, 
        simulate_outage=chaos_outage
    )

    latency_ms = round((time.perf_counter() - start_time) * 1000, 2)

    # 5. Calculate USD Cost
    prompt_tokens = response.usage.prompt_tokens if response.usage else 0
    completion_tokens = response.usage.completion_tokens if response.usage else 0
    total_tokens = response.usage.total_tokens if response.usage else 0
    cost_usd = calculate_cost(request.model, prompt_tokens, completion_tokens, is_cached=False)

    # 6. Async Ledger Write via Background Tasks
    background_tasks.add_task(
        record_usage_in_db,
        tenant_id=tenant.id,
        model=request.model,
        provider=used_provider,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        total_tokens=total_tokens,
        cost_usd=cost_usd,
        latency_ms=latency_ms,
        is_cached=False
    )

    # 7. Write Response to Redis Cache
    await cache.set(request, response.model_dump())

    return response

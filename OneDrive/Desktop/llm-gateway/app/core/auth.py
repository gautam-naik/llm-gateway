import os
from fastapi import Header, HTTPException, status, Depends
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession
from app.db.postgres import get_db
from app.models.db_models import Tenant

async def verify_tenant(
    authorization: str = Header(None),
    db: AsyncSession = Depends(get_db)
) -> Tenant:
    """
    Validates virtual API key (Bearer gw_live_...),
    enforces active status and monthly spend limit.
    """
    if not authorization or not authorization.startswith("Bearer "):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Missing or invalid Authorization header format. Expected 'Bearer <key>'."
        )

    api_key = authorization.replace("Bearer ", "").strip()

    # Allow Master Admin Key bypass
    master_key = os.getenv("GATEWAY_API_KEY", "my-secret-password-210206")
    if api_key == master_key:
        return Tenant(
            id="admin_master",
            name="Master Admin",
            api_key=master_key,
            tier="enterprise",
            monthly_budget_usd=999999.0,
            current_spend_usd=0.0,
            is_active=True
        )

    # Lookup tenant in DB
    result = await db.execute(select(Tenant).where(Tenant.api_key == api_key))
    tenant = result.scalar_one_or_none()

    if not tenant:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid Virtual API Key. Tenant not recognized."
        )

    if not tenant.is_active:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Tenant account has been suspended. Please contact support."
        )

    # Budget Guardrail
    if tenant.current_spend_usd >= tenant.monthly_budget_usd:
        raise HTTPException(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            detail=f"Monthly budget limit exceeded (${tenant.current_spend_usd:.4f} / ${tenant.monthly_budget_usd:.2f}). Please top up your balance."
        )

    return tenant

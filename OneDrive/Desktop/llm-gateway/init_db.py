import asyncio
from sqlalchemy import select
from app.db.postgres import engine, Base, AsyncSessionLocal
from app.models.db_models import Tenant, UsageLedger

async def init():
    if not engine:
        print("ERROR: DATABASE_URL not set in .env")
        return

    print("Connecting to Supabase PostgreSQL...")
    async with engine.begin() as conn:
        print("Creating tables (tenants, usage_ledger) if not exist...")
        await conn.run_sync(Base.metadata.create_all)

    print("Seeding test tenants...")
    async with AsyncSessionLocal() as session:
        result = await session.execute(select(Tenant).where(Tenant.id == "tenant_alpha"))
        alpha = result.scalar_one_or_none()
        if not alpha:
            session.add(Tenant(
                id="tenant_alpha",
                name="Alpha Enterprise",
                api_key="gw_live_alpha_001",
                tier="pro",
                monthly_budget_usd=10.00,
                current_spend_usd=0.00,
                is_active=True
            ))
            print("  + Seeded Tenant: Alpha Enterprise (Key: gw_live_alpha_001, Budget: $10.00)")

        result = await session.execute(select(Tenant).where(Tenant.id == "tenant_broke"))
        broke = result.scalar_one_or_none()
        if not broke:
            session.add(Tenant(
                id="tenant_broke",
                name="Broke Startup",
                api_key="gw_live_broke_999",
                tier="free",
                monthly_budget_usd=1.00,
                current_spend_usd=1.50,
                is_active=True
            ))
            print("  + Seeded Tenant: Broke Startup (Key: gw_live_broke_999, Budget: $1.00, Spend: $1.50)")

        await session.commit()

    print("\nSUCCESS! Supabase schema initialized and seeded successfully.")

if __name__ == "__main__":
    asyncio.run(init())

import asyncio
import logging
import os

from sqlalchemy.ext.asyncio import async_sessionmaker
from sqlalchemy.future import select

from app.core.database import engine
from app.core.security import get_password_hash
from app.models.portfolio import Holding, Portfolio
from app.models.rbac import Role
from app.models.user import User

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

AsyncSessionLocal = async_sessionmaker(engine, expire_on_commit=False)

DEMO_PORTFOLIO_NAME = "Assessment Demo Portfolio"


async def seed_database() -> None:
    """Seed required roles plus an opt-in, development-only assessment account.

    Production/staging never receive the demo account unless an operator
    explicitly sets FINPILOT_SEED_DEMO_USER=1. The launcher opts in for the
    local assessment experience so a reviewer can test immediately.
    """
    logger.info("Starting database seeding...")

    async with AsyncSessionLocal() as db:
        roles = ["Admin", "Premium User", "Standard User"]
        for role_name in roles:
            result = await db.execute(select(Role).where(Role.name == role_name))
            if not result.scalars().first():
                logger.info("Seeding Role: %s", role_name)
                db.add(Role(name=role_name, description=f"{role_name} role"))
        await db.commit()

        seed_demo = os.getenv("FINPILOT_SEED_DEMO_USER", "0") == "1"
        if seed_demo:
            email = os.getenv("FINPILOT_DEMO_EMAIL", "demo@finpilot.ai")
            password = os.getenv("FINPILOT_DEMO_PASSWORD", "DemoPass123!")

            role_result = await db.execute(select(Role).where(Role.name == "Standard User"))
            standard_role = role_result.scalars().first()

            user_result = await db.execute(select(User).where(User.email == email))
            user = user_result.scalars().first()
            if user is None:
                logger.info("Seeding assessment demo user: %s", email)
                user = User(
                    email=email,
                    hashed_password=get_password_hash(password),
                    is_active=True,
                    is_verified=True,
                    role_id=standard_role.id if standard_role else None,
                )
                db.add(user)
                await db.flush()
            else:
                # Local assessment runs must be reproducible even if an earlier
                # database contains this demo email with a different password.
                user.hashed_password = get_password_hash(password)
                user.is_active = True
                user.is_verified = True
                if standard_role is not None:
                    user.role_id = standard_role.id
                await db.flush()

            portfolio_result = await db.execute(
                select(Portfolio).where(
                    Portfolio.user_id == user.id,
                    Portfolio.name == DEMO_PORTFOLIO_NAME,
                )
            )
            portfolio = portfolio_result.scalars().first()
            if portfolio is None:
                logger.info("Seeding assessment demo portfolio")
                portfolio = Portfolio(
                    user_id=user.id,
                    name=DEMO_PORTFOLIO_NAME,
                    description="Deterministic holdings for the investment-strategy assessment demo.",
                    currency="USD",
                    is_public=0,
                )
                db.add(portfolio)
                await db.flush()

            existing = await db.execute(
                select(Holding).where(Holding.portfolio_id == portfolio.id)
            )
            by_ticker = {h.ticker_symbol.upper(): h for h in existing.scalars().all()}
            demo_holdings = [
                ("VTI", "ETF", 10.0, 250.0),
                ("VXUS", "ETF", 20.0, 60.0),
                ("BND", "ETF", 15.0, 75.0),
            ]
            for ticker, asset_type, quantity, price in demo_holdings:
                if ticker not in by_ticker:
                    db.add(
                        Holding(
                            portfolio_id=portfolio.id,
                            ticker_symbol=ticker,
                            asset_type=asset_type,
                            quantity=quantity,
                            average_buy_price=price,
                            cost_basis=quantity * price,
                            realized_gain_loss=0.0,
                        )
                    )
            await db.commit()

    logger.info("Database seeding completed.")


if __name__ == "__main__":
    asyncio.run(seed_database())

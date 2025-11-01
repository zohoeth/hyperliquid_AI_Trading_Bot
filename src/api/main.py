"""FastAPI application entry point."""

from contextlib import asynccontextmanager
from typing import AsyncGenerator
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from loguru import logger

from src.config import settings
from src.data.database import db


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncGenerator[None, None]:
    """Application lifespan manager."""
    # Startup
    logger.info("Starting AI Trading Bot API...")
    logger.info(f"Environment: {settings.app_env}")
    logger.info(f"Trading enabled: {settings.trading_enabled}")

    # Initialize database
    await db.create_tables()
    logger.info("Database initialized")

    yield

    # Shutdown
    logger.info("Shutting down AI Trading Bot API...")
    await db.close()


def create_app() -> FastAPI:
    """Create and configure FastAPI application."""
    app = FastAPI(
        title="AI Trading Bot API",
        description="Multi-agent AI trading system for HyperLiquid",
        version="0.1.0",
        lifespan=lifespan,
        debug=settings.app_debug,
    )

    # CORS middleware
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"] if settings.is_development else [],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # Register routes
    # from src.api.routes import trades, agents, market
    # app.include_router(trades.router, prefix="/api/v1/trades", tags=["trades"])
    # app.include_router(agents.router, prefix="/api/v1/agents", tags=["agents"])
    # app.include_router(market.router, prefix="/api/v1/market", tags=["market"])

    @app.get("/")
    async def root() -> dict[str, str]:
        """Root endpoint."""
        return {
            "name": "AI Trading Bot API",
            "version": "0.1.0",
            "status": "operational",
            "environment": settings.app_env,
        }

    @app.get("/health")
    async def health() -> dict[str, str]:
        """Health check endpoint."""
        return {"status": "healthy"}

    return app


app = create_app()

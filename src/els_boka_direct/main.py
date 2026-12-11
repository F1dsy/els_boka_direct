"""ASGI application entry point."""

import asyncio
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from els_boka_direct.api.routes import router, v1_router
from els_boka_direct.core.config import get_settings
from els_boka_direct.services.service import ELSService


def create_app(
    els_service: ELSService | None = None,
) -> FastAPI:
    els_service = els_service or ELSService()
    development_auth_bypass = get_settings().environment == "development"

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        await els_service.close()

    app = FastAPI(
        title="ELS Boka Direkt API",
        description="A backend API for ELS Boka Direkt data.",
        version="0.1.0",
        lifespan=lifespan,
    )
    app.state.els_service = els_service
    app.state.development_auth_bypass = development_auth_bypass
    app.state.development_access_token = None
    app.state.development_auth_lock = asyncio.Lock()
    app.include_router(router)
    app.include_router(v1_router)
    return app


app = create_app()

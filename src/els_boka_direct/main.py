"""ASGI application entry point."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from els_boka_direct.api.routes import router, v1_router
from els_boka_direct.services.authentication import AuthenticationService


def create_app(
    authentication_service: AuthenticationService | None = None,
) -> FastAPI:
    auth_service = authentication_service or AuthenticationService()

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        yield
        await auth_service.close()

    app = FastAPI(
        title="ELS Boka Direkt API",
        description="A backend API for ELS Boka Direkt data.",
        version="0.1.0",
        lifespan=lifespan,
    )
    app.state.authentication_service = auth_service
    app.include_router(router)
    app.include_router(v1_router)
    return app


app = create_app()

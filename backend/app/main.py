from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app import __version__
from app.api import health, tracking
from app.tracking.factory import source_factory_from_env
from app.tracking.manager import TrackingManager
from app.tracking.source import SourceFactory

# No CORS middleware: the Vite dev proxy keeps all requests same-origin. The plan
# for production is the same: FastAPI will serve the built frontend (not built yet).


def create_app(source_factory: SourceFactory | None = None) -> FastAPI:
    factory = source_factory or source_factory_from_env()

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        async with TrackingManager(factory) as manager:
            app.state.tracking = manager
            yield

    app = FastAPI(title="NexusMirror API", version=__version__, lifespan=lifespan)
    app.include_router(health.router, prefix="/api")
    app.include_router(tracking.router)
    return app


app = create_app()

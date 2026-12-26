from fastapi import FastAPI

from app import __version__
from app.api import health

# No CORS middleware: the Vite dev proxy keeps all requests same-origin. The plan
# for production is the same: FastAPI will serve the built frontend (not built yet).


def create_app() -> FastAPI:
    app = FastAPI(title="NexusMirror API", version=__version__)
    app.include_router(health.router, prefix="/api")
    return app


app = create_app()

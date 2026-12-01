"""Start the SectorWatch API and optional development roster."""

from contextlib import asynccontextmanager
import logging
from collections.abc import AsyncIterator

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.core.config import get_settings
from app.core.database import SessionLocal, engine
from app.core.seed import seed_database
from app.routers.auth import router as auth_router
from app.routers.incidents import router as incidents_router
from app.routers.stations import router as stations_router
from app.routers.audit import router as audit_router

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Seed only when explicitly enabled; fail startup if seeding fails."""
    if get_settings().SEED_ON_STARTUP:
        try:
            async with SessionLocal() as session:
                await seed_database(session)
        except Exception:
            logger.exception("Development roster seed failed")
            raise
    try:
        yield
    finally:
        await engine.dispose()


app = FastAPI(title="SectorWatch Ops API", version="0.1.0", description="Ground-station operations authentication", lifespan=lifespan)
app.add_middleware(CORSMiddleware, allow_origins=get_settings().origins, allow_credentials=True, allow_methods=["*"], allow_headers=["*"])
app.include_router(auth_router)
app.include_router(incidents_router)
app.include_router(stations_router)
app.include_router(audit_router)


@app.get("/api/health", tags=["health"], summary="Check service liveness")
async def health() -> dict[str, str]:
    """Report process liveness without querying a dependency."""
    return {"status": "ok"}

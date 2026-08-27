from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import HTMLResponse
from fastapi.staticfiles import StaticFiles

from backend.api.routes import companies, comparison, hypotheses, market
from backend.core.config import get_settings
from backend.db.base import Base, engine

STATIC_DIR = Path(__file__).with_name("static")
DASHBOARD_HTML = (STATIC_DIR / "dashboard.html").read_text(encoding="utf-8")
MARKET_HTML = (STATIC_DIR / "market.html").read_text(encoding="utf-8")
COMPARISON_HTML = (STATIC_DIR / "comparison.html").read_text(encoding="utf-8")


@asynccontextmanager
async def lifespan(_: FastAPI):
    # Alembic owns production migrations. create_all keeps the local MVP zero-config.
    Base.metadata.create_all(bind=engine)
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    application = FastAPI(
        title=settings.app_name,
        version="0.1.0",
        description="Evidence-first company and job market intelligence API",
        lifespan=lifespan,
    )
    application.include_router(companies.router, prefix=settings.api_prefix)
    application.include_router(comparison.router, prefix=settings.api_prefix)
    application.include_router(hypotheses.router, prefix=settings.api_prefix)
    application.include_router(market.router, prefix=settings.api_prefix)
    application.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    @application.get("/company/{company_id}", include_in_schema=False)
    async def company_dashboard(company_id: int) -> HTMLResponse:
        return HTMLResponse(DASHBOARD_HTML)

    @application.get("/market", include_in_schema=False)
    async def market_dashboard() -> HTMLResponse:
        return HTMLResponse(MARKET_HTML)

    @application.get("/compare", include_in_schema=False)
    async def comparison_dashboard() -> HTMLResponse:
        return HTMLResponse(COMPARISON_HTML)

    @application.get("/health", tags=["system"])
    async def health() -> dict[str, str]:
        return {"status": "ok", "version": "0.1.0"}

    return application


app = create_app()

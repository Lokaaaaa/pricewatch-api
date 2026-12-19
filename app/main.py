from contextlib import asynccontextmanager
import structlog
from fastapi import Depends, FastAPI, HTTPException, status
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.v1.keys import router as keys_router
from app.api.v1.products import router as products_router

from app.core.config import get_settings
from app.db.database import engine, get_db




logger = structlog.get_logger(__name__)
settings = get_settings()


@asynccontextmanager
async def lifespan(app: FastAPI):
    logger.info("app_startup", app_name=settings.APP_NAME, env=settings.APP_ENV)
    yield
    await engine.dispose()
    logger.info("app_shutdown")


app = FastAPI(
    title="PriceWatch API",
    description="Асинхронный B2B-сервис мониторинга цен конкурентов с историей изменений и алертами в Telegram.",
    version="1.0.0",
    lifespan=lifespan,
)

app.include_router(products_router, prefix="/api/v1")
app.include_router(keys_router, prefix="/api/v1")



@app.get("/health", tags=["System"])
async def healthcheck(db: AsyncSession = Depends(get_db)) -> dict[str, str]:
    """Проверка готовности сервиса и соединения с PostgreSQL."""
    try:
        await db.execute(text("SELECT 1"))
        return {"status": "ok", "database": "connected"}
    except Exception as exc:
        logger.error("healthcheck_failed", error=str(exc))
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database connection failed",
        ) from exc

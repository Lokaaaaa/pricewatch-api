import structlog
from arq.connections import RedisSettings
from arq.cron import cron
from sqlalchemy import select

from app.core.config import get_settings
from app.db.database import async_session_factory
from app.db.models import TrackedProduct
from app.services.monitoring import PriceMonitoringService

logger = structlog.get_logger(__name__)
settings = get_settings()

async def check_single_product_task(ctx: dict, product_id: int) -> None:
    """Фоновая задача проверки одного конкретного товара из очереди Redis."""
    async with async_session_factory() as session:
        service = PriceMonitoringService(session=session)
        await service.check_product(product_id)

async def scheduled_check_all_products(ctx: dict) -> None:
    """Периодическая cron-задача: ставит в очередь проверку всех активных товаров."""
    async with async_session_factory() as session:
        stmt = select(TrackedProduct.id).where(TrackedProduct.is_active.is_(True))
        product_ids = list((await session.execute(stmt)).scalars().all())

    logger.info("scheduled_check_started", total_products=len(product_ids))
    redis = ctx["redis"]
    for pid in product_ids:
        await redis.enqueue_job("check_single_product_task", pid)

class WorkerSettings:
    functions = [check_single_product_task]
    cron_jobs = [
        cron(scheduled_check_all_products, minute={0, 30}),
    ]
    redis_settings = RedisSettings.from_dsn(settings.REDIS_URL)

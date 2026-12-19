from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.database import get_db
from app.db.models import PriceHistory, TrackedProduct
from app.schemas.product import PriceHistoryRead, ProductCreate, ProductRead
from app.services.monitoring import PriceMonitoringService

from sqlalchemy.orm import selectinload
from app.schemas.product import PriceHistoryRead, ProductCreate, ProductRead, ProductWithHistoryRead


from app.api.deps import get_current_api_key
from app.db.models import ApiKey


router = APIRouter(prefix="/products", tags=["Products"])


@router.post("", response_model=ProductRead, status_code=status.HTTP_201_CREATED)
async def create_product(payload: ProductCreate, db: AsyncSession = Depends(get_db)) -> TrackedProduct:
    """Добавляет новый товар конкурента в мониторинг."""
    product = TrackedProduct(
        url=str(payload.url),
        shop_name=payload.shop_name,
        title=payload.title,
        price_selector=payload.price_selector,
        title_selector=payload.title_selector,
        stock_selector=payload.stock_selector,
        parser_type=payload.parser_type,
        target_price=payload.target_price,
        currency=payload.currency.upper(),
    )
    db.add(product)
    await db.commit()
    await db.refresh(product)
    return product


@router.get("", response_model=list[ProductRead])
async def list_products(
    shop_name: str | None = None,
    only_active: bool = True,
    db: AsyncSession = Depends(get_db),
) -> list[TrackedProduct]:
    """Возвращает список отслеживаемых товаров с фильтрацией по магазину."""
    stmt = select(TrackedProduct).order_by(TrackedProduct.id.desc())
    if only_active:
        stmt = stmt.where(TrackedProduct.is_active.is_(True))
    if shop_name:
        stmt = stmt.where(TrackedProduct.shop_name == shop_name)
    result = await db.execute(stmt)
    return list(result.scalars().all())


@router.post("/{product_id}/check", response_model=ProductRead)
async def trigger_product_check(
    product_id: int,
    db: AsyncSession = Depends(get_db),
    api_key: ApiKey = Depends(get_current_api_key),
) -> TrackedProduct:
    """Принудительно запускает парсинг и списывает 1 кредит с B2B-ключа."""
    service = PriceMonitoringService(session=db)
    product = await service.check_product(product_id)
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Товар не найден или неактивен")
    api_key.credits_remaining -= 1
    await db.commit()
    return product


@router.get("/with-history", response_model=list[ProductWithHistoryRead])
async def list_products_with_history(db: AsyncSession = Depends(get_db)) -> list[TrackedProduct]:
    """Отдаёт все активные товары вместе с историей цен ровно за 2 SQL-запроса (без N+1)."""
    stmt = (
        select(TrackedProduct)
        .where(TrackedProduct.is_active.is_(True))
        .options(selectinload(TrackedProduct.history))
        .order_by(TrackedProduct.id.desc())
    )
    result = await db.execute(stmt)
    return list(result.scalars().all())




@router.get("/{product_id}/history", response_model=list[PriceHistoryRead])
async def get_product_history(
    product_id: int,
    limit: int = 50,
    db: AsyncSession = Depends(get_db),
) -> list[PriceHistory]:
    """Возвращает историю изменений цены конкретного товара."""
    stmt = (
        select(PriceHistory)
        .where(PriceHistory.product_id == product_id)
        .order_by(PriceHistory.parsed_at.desc())
        .limit(min(limit, 500))
    )
    result = await db.execute(stmt)
    return list(result.scalars().all())


@router.delete("/{product_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_product(product_id: int, db: AsyncSession = Depends(get_db)) -> None:
    """Удаляет товар из мониторинга."""
    product = (await db.execute(select(TrackedProduct).where(TrackedProduct.id == product_id))).scalar_one_or_none()
    if not product:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Товар не найден")
    await db.delete(product)
    await db.commit()

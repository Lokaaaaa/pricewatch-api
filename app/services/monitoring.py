import hashlib
from datetime import datetime, timezone
from decimal import Decimal
import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import Alert, ApiKey, PriceHistory, TrackedProduct
from app.parsers.base import ParserError
from app.parsers.registry import get_parser
from app.services.notifier import TelegramNotifier

logger = structlog.get_logger(__name__)


def build_source_hash(product_id: int, price: Decimal, in_stock: bool) -> str:
    """Формирует детерминированный SHA-256 хэш состояния товара для идемпотентности истории."""
    raw = f"{product_id}:{price:.2f}:{int(in_stock)}"
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


class PriceMonitoringService:
    """Сервис бизнес-логики проверки цен, сохранения истории и генерации алертов."""

    def __init__(self, session: AsyncSession, notifier: TelegramNotifier | None = None) -> None:
        self._session = session
        self._notifier = notifier or TelegramNotifier()

    async def check_product(self, product_id: int) -> TrackedProduct | None:
        stmt = select(TrackedProduct).where(TrackedProduct.id == product_id)
        product = (await self._session.execute(stmt)).scalar_one_or_none()

        if not product or not product.is_active:
            logger.info("product_check_skipped", product_id=product_id, reason="inactive_or_not_found")
            return None

        # Проверяем баланс B2B-клиента, если товар привязан к ApiKey
        api_key: ApiKey | None = None
        if product.api_key_id:
            api_key = (
                await self._session.execute(select(ApiKey).where(ApiKey.id == product.api_key_id))
            ).scalar_one_or_none()
            if api_key and (not api_key.is_active or api_key.credits_remaining <= 0):
                logger.warning("product_check_blocked", product_id=product.id, reason="insufficient_credits")
                return product

        parser = get_parser(product.parser_type)
        try:
            result = await parser.parse(
                url=product.url,
                price_selector=product.price_selector,
                title_selector=product.title_selector,
                stock_selector=product.stock_selector,
            )
        except ParserError as exc:
            logger.error("product_parse_failed", product_id=product.id, url=product.url, error=str(exc))
            product.last_checked_at = datetime.now(timezone.utc)
            await self._session.commit()
            return product

        now = datetime.now(timezone.utc)
        old_price = product.current_price
        old_stock = product.in_stock

        new_hash = build_source_hash(product.id, result.price, result.in_stock)

        # Проверяем последнюю запись в истории, чтобы не плодить дубли при неизменной цене
        last_hist_stmt = (
            select(PriceHistory)
            .where(PriceHistory.product_id == product.id)
            .order_by(PriceHistory.parsed_at.desc())
            .limit(1)
        )
        last_hist = (await self._session.execute(last_hist_stmt)).scalar_one_or_none()

        if last_hist is None or last_hist.source_hash != new_hash:
            history_row = PriceHistory(
                product_id=product.id,
                price=result.price,
                in_stock=result.in_stock,
                source_hash=new_hash,
                parsed_at=now,
            )
            self._session.add(history_row)

        # Обновляем карточку товара
        if result.title and not product.title:
            product.title = result.title
        product.current_price = result.price
        product.in_stock = result.in_stock
        product.last_checked_at = now

        if api_key:
            api_key.credits_remaining -= 1

        # Проверяем условия срабатывания триггера уведомления
        alert_reason = self._evaluate_alert_trigger(product, old_price, old_stock, result.price, result.in_stock)
        if alert_reason:
            msg = (
                f"📉 {alert_reason}\n"
                f"🏪 Магазин: {product.shop_name}\n"
                f"📦 Товар: {product.title or product.url}\n"
                f"💰 Цена: {old_price or '—'} -> {result.price} {product.currency}\n"
                f"🔗 {product.url}"
            )
            sent = await self._notifier.send_alert(msg)
            alert_row = Alert(
                product_id=product.id,
                old_price=old_price,
                new_price=result.price,
                message=msg,
                status="sent" if sent else "failed",
                sent_at=now,
            )
            self._session.add(alert_row)

        await self._session.commit()
        await self._session.refresh(product)
        logger.info(
            "product_checked",
            product_id=product.id,
            price=str(result.price),
            in_stock=result.in_stock,
            alert_triggered=bool(alert_reason),
        )
        return product

    @staticmethod
    def _evaluate_alert_trigger(
        product: TrackedProduct,
        old_price: Decimal | None,
        old_stock: bool,
        new_price: Decimal,
        new_stock: bool,
    ) -> str | None:
        if not old_stock and new_stock:
            return "Товар снова появился в наличии!"
        if product.target_price is not None and new_price <= product.target_price:
            if old_price is None or old_price > product.target_price or new_price < old_price:
                return f"Цена достигла целевого порога ({product.target_price} {product.currency})!"
        if old_price is not None and new_price < old_price:
            return "Цена у конкурента снизилась!"
        return None

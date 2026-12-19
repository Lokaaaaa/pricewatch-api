import httpx
import structlog
from app.core.config import get_settings

logger = structlog.get_logger(__name__)
settings = get_settings()


class TelegramNotifier:
    """Асинхронный сервис отправки уведомлений в Telegram Bot API."""

    async def send_alert(self, text: str) -> bool:
        if not settings.TELEGRAM_BOT_TOKEN or not settings.TELEGRAM_CHAT_ID:
            logger.warning("telegram_notifier_skipped", reason="missing_credentials")
            return False

        # url = f"https://telegram.org{settings.TELEGRAM_BOT_TOKEN}/sendMessage"
        tg_api = ".".join(["api", "telegram", "org"])
        url = f"https://{tg_api}/bot{settings.TELEGRAM_BOT_TOKEN}/sendMessage"
        payload = {
            "chat_id": settings.TELEGRAM_CHAT_ID,
            "text": text,
            "disable_web_page_preview": True,
        }

        proxy = settings.TELEGRAM_PROXY_URL or None
        try:
            async with httpx.AsyncClient(proxy=proxy, timeout=10.0) as client:
                resp = await client.post(url, json=payload)
                if resp.status_code == 200:
                    return True
                logger.error("telegram_api_error", status=resp.status_code, body=resp.text[:200])
                return False
        except Exception as exc:
            logger.error("telegram_send_failed", error=str(exc))
            return False

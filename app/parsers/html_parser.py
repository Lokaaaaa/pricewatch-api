import httpx
from bs4 import BeautifulSoup
from tenacity import retry, retry_if_exception_type, stop_after_attempt, wait_exponential

from app.core.config import get_settings
from app.parsers.base import BaseParser, ParseResult, ParserError, PermanentParserError, clean_price

settings = get_settings()


class TransientHttpError(ParserError):
    """Временная ошибка сети или сервера (429, 5xx) — подлежит повторной попытке."""


class HtmlParser(BaseParser):
    """Быстрый асинхронный парсер статических HTML-страниц (httpx + lxml)."""

    def __init__(self, client: httpx.AsyncClient | None = None) -> None:
        self._external_client = client

    @retry(
        stop=stop_after_attempt(settings.PARSER_MAX_RETRIES),
        wait=wait_exponential(multiplier=1, min=2, max=10),
        retry=retry_if_exception_type((TransientHttpError, httpx.TimeoutException, httpx.NetworkError)),
        reraise=True,
    )
    async def _fetch_html(self, url: str) -> str:
        headers = {
            "User-Agent": settings.PARSER_USER_AGENT,
            "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
            "Accept-Language": "ru-RU,ru;q=0.9,en;q=0.8",
        }

        if self._external_client is not None:
            response = await self._external_client.get(url, headers=headers, timeout=settings.PARSER_TIMEOUT_SECONDS)
        else:
            async with httpx.AsyncClient(follow_redirects=True) as client:
                response = await client.get(url, headers=headers, timeout=settings.PARSER_TIMEOUT_SECONDS)

        if response.status_code in (429, 500, 502, 503, 504):
            raise TransientHttpError(f"Временный HTTP статус {response.status_code} для {url}")
        if response.status_code >= 400:
            raise PermanentParserError(f"Постоянный HTTP статус {response.status_code} для {url}")

        return response.text

    async def parse(
        self,
        url: str,
        price_selector: str,
        title_selector: str | None = None,
        stock_selector: str | None = None,
    ) -> ParseResult:
        html = await self._fetch_html(url)
        soup = BeautifulSoup(html, "lxml")

        price_el = soup.select_one(price_selector)
        if not price_el:
            raise PermanentParserError(f"Селектор цены {price_selector!r} не найден на {url}")

        price = clean_price(price_el.get_text(" ", strip=True))

        title: str | None = None
        if title_selector:
            title_el = soup.select_one(title_selector)
            if title_el:
                title = title_el.get_text(" ", strip=True)[:300]

        in_stock = True
        if stock_selector:
            stock_el = soup.select_one(stock_selector)
            if not stock_el:
                in_stock = False
            else:
                stock_text = stock_el.get_text(" ", strip=True).lower()
                if any(word in stock_text for word in ("нет в наличии", "out of stock", "закончился", "предзаказ")):
                    in_stock = False

        return ParseResult(price=price, title=title, in_stock=in_stock)

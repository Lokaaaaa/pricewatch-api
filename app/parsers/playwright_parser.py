from playwright.async_api import async_playwright

from app.core.config import get_settings
from app.parsers.base import BaseParser, ParseResult, PermanentParserError, clean_price

settings = get_settings()


class PlaywrightParser(BaseParser):
    """Адаптер для динамических SPA/JS-сайтов, где цена рендерится после выполнения JavaScript."""

    async def parse(
        self,
        url: str,
        price_selector: str,
        title_selector: str | None = None,
        stock_selector: str | None = None,
    ) -> ParseResult:
        async with async_playwright() as p:
            browser = await p.chromium.launch(headless=True)
            context = await browser.new_context(user_agent=settings.PARSER_USER_AGENT, locale="ru-RU")
            page = await context.new_page()

            # Блокируем загрузку тяжёлых картинок, шрифтов и медиа для экономии трафика и скорости
            await page.route(
                "**/*",
                lambda route: route.abort()
                if route.request.resource_type in ("image", "media", "font")
                else route.continue_(),
            )

            try:
                await page.goto(url, wait_until="domcontentloaded", timeout=settings.PARSER_TIMEOUT_SECONDS * 1000)
                await page.wait_for_selector(price_selector, timeout=10000)

                raw_price = await page.inner_text(price_selector)
                price = clean_price(raw_price)

                title: str | None = None
                if title_selector:
                    title_el = await page.query_selector(title_selector)
                    if title_el:
                        title = (await title_el.inner_text()).strip()[:300]

                in_stock = True
                if stock_selector:
                    stock_el = await page.query_selector(stock_selector)
                    if not stock_el:
                        in_stock = False
                    else:
                        stock_txt = (await stock_el.inner_text()).lower()
                        if any(w in stock_txt for w in ("нет в наличии", "out of stock", "закончился")):
                            in_stock = False

                return ParseResult(price=price, title=title, in_stock=in_stock)
            except Exception as exc:
                raise PermanentParserError(f"Ошибка Playwright при парсинге {url}: {exc}") from exc
            finally:
                await browser.close()

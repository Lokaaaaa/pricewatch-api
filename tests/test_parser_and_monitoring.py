from decimal import Decimal
import httpx
import pytest
from pytest_httpx import HTTPXMock

from app.parsers.base import PermanentParserError, clean_price
from app.parsers.html_parser import HtmlParser
from app.services.monitoring import build_source_hash


def test_clean_price_formats():
    assert clean_price(" 118 750,50 ₽ ") == Decimal("118750.50")
    assert clean_price("$1,299.99") == Decimal("1299.99")
    assert clean_price("4500 руб.") == Decimal("4500")

    with pytest.raises(PermanentParserError):
        clean_price("Нет цены")


@pytest.mark.asyncio
async def test_html_parser_success(httpx_mock: HTTPXMock):
    sample_html = """
    <html>
      <body>
        <h1 class="item-title">Диагностический сканер Launch X431</h1>
        <div class="item-price">118 750 ₽</div>
        <span class="stock-status">В наличии</span>
      </body>
    </html>
    """
    test_url = "https://example.com"
    httpx_mock.add_response(url=test_url, html=sample_html, status_code=200)

    async with httpx.AsyncClient() as client:
        parser = HtmlParser(client=client)
        result = await parser.parse(
            url=test_url,
            price_selector=".item-price",
            title_selector=".item-title",
            stock_selector=".stock-status",
        )

    assert result.price == Decimal("118750")
    assert result.title == "Диагностический сканер Launch X431"
    assert result.in_stock is True


@pytest.mark.asyncio
async def test_html_parser_404_raises_permanent_error(httpx_mock: HTTPXMock):
    test_url = "https://example.com"
    httpx_mock.add_response(url=test_url, status_code=404)

    async with httpx.AsyncClient() as client:
        parser = HtmlParser(client=client)
        with pytest.raises(PermanentParserError):
            await parser.parse(url=test_url, price_selector=".price")


def test_source_hash_idempotency():
    h1 = build_source_hash(1, Decimal("1000.00"), True)
    h2 = build_source_hash(1, Decimal("1000.0"), True)
    h3 = build_source_hash(1, Decimal("990.00"), True)

    assert h1 == h2
    assert h1 != h3

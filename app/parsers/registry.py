from app.parsers.base import BaseParser
from app.parsers.html_parser import HtmlParser
from app.parsers.playwright_parser import PlaywrightParser

_PARSERS: dict[str, type[BaseParser]] = {
    "html": HtmlParser,
    "playwright": PlaywrightParser,
}


def get_parser(parser_type: str) -> BaseParser:
    """Фабрика парсеров по типу стратегии из БД."""
    parser_cls = _PARSERS.get(parser_type.lower())
    if not parser_cls:
        raise ValueError(f"Неизвестный тип парсера: {parser_type!r}. Доступны: {list(_PARSERS)}")
    return parser_cls()

import re
from abc import ABC, abstractmethod
from dataclasses import dataclass
from decimal import Decimal, InvalidOperation


class ParserError(Exception):
    """Базовое исключение слоя парсинга."""


class PermanentParserError(ParserError):
    """Невосстановимая ошибка (например, 404 или невалидный селектор) — ретраи не нужны."""


@dataclass(frozen=True, slots=True)
class ParseResult:
    """Единый контракт результата любого парсера."""
    price: Decimal
    title: str | None = None
    in_stock: bool = True


def clean_price(raw_text: str) -> Decimal:
    """Извлекает числовое значение цены из произвольной строки ('118 750,50 ₽' -> Decimal('118750.50'))."""
    if not raw_text:
        raise PermanentParserError("Пустая строка цены")

    # Оставляем только цифры, точки и запятые
    cleaned = re.sub(r"[^\d.,]", "", raw_text.strip())
    if not cleaned:
        raise PermanentParserError(f"Не удалось найти цифры в цене: {raw_text!r}")

    # Если есть и точка, и запятая (например, '1,299.50' или '1.299,50')
    if "," in cleaned and "." in cleaned:
        if cleaned.rfind(",") > cleaned.rfind("."):
            cleaned = cleaned.replace(".", "").replace(",", ".")
        else:
            cleaned = cleaned.replace(",", "")
    elif "," in cleaned:
        # Проверяем, дробная это часть (,50) или разделитель тысяч (12,500)
        parts = cleaned.split(",")
        if len(parts[-1]) == 2:
            cleaned = "".join(parts[:-1]) + "." + parts[-1]
        else:
            cleaned = "".join(parts)

    try:
        value = Decimal(cleaned)
    except InvalidOperation as exc:
        raise PermanentParserError(f"Ошибка конвертации цены {cleaned!r} в Decimal") from exc

    if value <= 0:
        raise PermanentParserError(f"Некорректная цена <= 0: {value}")
    return value


class BaseParser(ABC):
    """Абстрактный базовый класс для всех стратегий парсинга."""

    @abstractmethod
    async def parse(
        self,
        url: str,
        price_selector: str,
        title_selector: str | None = None,
        stock_selector: str | None = None,
    ) -> ParseResult:
        """Загружает страницу и возвращает нормализованный ParseResult."""
        raise NotImplementedError

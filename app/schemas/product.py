from datetime import datetime
from decimal import Decimal
from pydantic import BaseModel, ConfigDict, Field, HttpUrl


class ProductCreate(BaseModel):
    url: HttpUrl
    shop_name: str = Field(..., min_length=1, max_length=100, examples=["Launch-Shop"])
    title: str | None = Field(default=None, max_length=300)
    price_selector: str = Field(..., min_length=1, max_length=255, examples=[".product-price"])
    title_selector: str | None = Field(default=None, max_length=255, examples=["h1.product-title"])
    stock_selector: str | None = Field(default=None, max_length=255)
    parser_type: str = Field(default="html", pattern="^(html|playwright)$")
    target_price: Decimal | None = Field(default=None, gt=0)
    currency: str = Field(default="RUB", min_length=3, max_length=10)


class ProductRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    url: str
    shop_name: str
    title: str | None
    price_selector: str
    parser_type: str
    current_price: Decimal | None
    target_price: Decimal | None
    currency: str
    in_stock: bool
    is_active: bool
    last_checked_at: datetime | None
    created_at: datetime


class PriceHistoryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    price: Decimal
    in_stock: bool
    parsed_at: datetime


class ProductWithHistoryRead(ProductRead):
    history: list[PriceHistoryRead] = []

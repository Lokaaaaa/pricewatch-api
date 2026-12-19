import secrets
from fastapi import APIRouter, Depends, status
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession

from app.api.deps import get_current_api_key, hash_api_key
from app.db.database import get_db
from app.db.models import ApiKey

router = APIRouter(prefix="/keys", tags=["B2B API Keys"])


class ApiKeyCreateRequest(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    initial_credits: int = Field(default=100, ge=1, le=100000)


class ApiKeyCreateResponse(BaseModel):
    name: str
    api_key: str
    credits_remaining: int


class ApiKeyBalanceResponse(BaseModel):
    name: str
    credits_remaining: int
    is_active: bool


@router.post("", response_model=ApiKeyCreateResponse, status_code=status.HTTP_201_CREATED)
async def create_api_key(
    payload: ApiKeyCreateRequest,
    db: AsyncSession = Depends(get_db),
) -> ApiKeyCreateResponse:
    """Генерирует новый B2B API-ключ и сохраняет в БД только его SHA-256 хэш."""
    raw_key = f"pw_live_{secrets.token_urlsafe(24)}"
    db_key = ApiKey(
        name=payload.name,
        key_hash=hash_api_key(raw_key),
        credits_remaining=payload.initial_credits,
        is_active=True,
    )
    db.add(db_key)
    await db.commit()
    return ApiKeyCreateResponse(
        name=db_key.name,
        api_key=raw_key,
        credits_remaining=db_key.credits_remaining,
    )


@router.get("/me", response_model=ApiKeyBalanceResponse)
async def get_my_balance(api_key: ApiKey = Depends(get_current_api_key)) -> ApiKeyBalanceResponse:
    """Возвращает остаток кредитов для переданного X-API-Key."""
    return ApiKeyBalanceResponse(
        name=api_key.name,
        credits_remaining=api_key.credits_remaining,
        is_active=api_key.is_active,
    )

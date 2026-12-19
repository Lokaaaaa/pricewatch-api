import pytest
from httpx import ASGITransport, AsyncClient

from app.api.deps import hash_api_key
from app.db.database import get_db
from app.db.models import ApiKey
from app.main import app


class FakeExecuteResult:
    def __init__(self, item: ApiKey | None) -> None:
        self._item = item

    def scalar_one_or_none(self) -> ApiKey | None:
        return self._item


class FakeAsyncSession:
    """Лёгкая in-memory имитация AsyncSession для интеграционных HTTP-тестов."""

    def __init__(self) -> None:
        self.keys_by_hash: dict[str, ApiKey] = {}
        self._pending: list[ApiKey] = []

    def add(self, obj: ApiKey) -> None:
        self._pending.append(obj)

    async def commit(self) -> None:
        for obj in self._pending:
            self.keys_by_hash[obj.key_hash] = obj
        self._pending.clear()

    async def execute(self, stmt) -> FakeExecuteResult:
        # Достаём переданный key_hash из параметров скомпилированного SQL-запроса
        compiled = stmt.compile()
        key_hash = next((v for v in compiled.params.values() if isinstance(v, str) and len(v) == 64), None)
        found = self.keys_by_hash.get(key_hash) if key_hash else None
        if found and not found.is_active:
            found = None
        return FakeExecuteResult(found)


def test_hash_api_key_is_deterministic_and_hidden() -> None:
    raw = "pw_live_secret_token_123"
    hashed_1 = hash_api_key(raw)
    hashed_2 = hash_api_key(raw)

    assert hashed_1 == hashed_2
    assert raw not in hashed_1
    assert len(hashed_1) == 64


@pytest.mark.asyncio
async def test_b2b_api_key_full_lifecycle() -> None:
    fake_db = FakeAsyncSession()

    async def override_get_db():
        yield fake_db

    app.dependency_overrides[get_db] = override_get_db

    try:
        transport = ASGITransport(app=app)
        async with AsyncClient(transport=transport, base_url="http://test") as client:
            # 1. Запрос без заголовка X-API-Key -> 401 Unauthorized
            res_unauth = await client.get("/api/v1/keys/me")
            assert res_unauth.status_code == 401

            # 2. Выпуск нового B2B-ключа через POST /api/v1/keys -> 201 Created
            res_create = await client.post(
                "/api/v1/keys",
                json={"name": "Acme Corp", "initial_credits": 2},
            )
            assert res_create.status_code == 201
            data = res_create.json()
            raw_key = data["api_key"]
            assert raw_key.startswith("pw_live_")
            assert data["credits_remaining"] == 2

            # 3. Проверка баланса с валидным ключом -> 200 OK
            res_me = await client.get("/api/v1/keys/me", headers={"X-API-Key": raw_key})
            assert res_me.status_code == 200
            assert res_me.json()["credits_remaining"] == 2

            # 4. Имитируем обнуление баланса -> сервер должен вернуть 402 Payment Required
            fake_db.keys_by_hash[hash_api_key(raw_key)].credits_remaining = 0
            res_empty = await client.get("/api/v1/keys/me", headers={"X-API-Key": raw_key})
            assert res_empty.status_code == 402
    finally:
        app.dependency_overrides.clear()

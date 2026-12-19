
from app.api.deps import hash_api_key


def test_hash_api_key_is_deterministic_and_hidden():
    raw = "pw_live_secret_token_123"
    hashed_1 = hash_api_key(raw)
    hashed_2 = hash_api_key(raw)

    assert hashed_1 == hashed_2
    assert raw not in hashed_1
    assert len(hashed_1) == 64

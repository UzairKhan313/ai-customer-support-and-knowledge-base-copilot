from app.services.token_service import hash_token


def test_hash_is_sha256_hex():
    hashed = hash_token("some-random-token")
    assert len(hashed) == 64
    assert all(c in "0123456789abcdef" for c in hashed)


def test_hash_is_deterministic():
    # Same input → same hash, so we can look tokens up by hash
    assert hash_token("abc") == hash_token("abc")


def test_hash_differs_from_raw_token():
    assert hash_token("abc") != "abc"
    assert hash_token("abc") != hash_token("abd")

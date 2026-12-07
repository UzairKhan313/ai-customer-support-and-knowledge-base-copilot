from app.core.security import hash_password, verify_password


def test_hash_is_not_plain_text():
    hashed = hash_password("MySecret123")
    assert hashed != "MySecret123"
    assert hashed.startswith("$argon2")


def test_verify_correct_password():
    hashed = hash_password("MySecret123")
    assert verify_password("MySecret123", hashed) is True


def test_verify_wrong_password():
    hashed = hash_password("MySecret123")
    assert verify_password("WrongPass456", hashed) is False


def test_same_password_gives_different_hashes():
    # Random salt → two hashes of the same password must differ
    assert hash_password("MySecret123") != hash_password("MySecret123")

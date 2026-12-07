from pwdlib import PasswordHash

# Argon2id with secure default parameters
password_hash = PasswordHash.recommended()


def hash_password(password: str) -> str:
    """Hash a plain password. Each call uses a new random salt."""
    return password_hash.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Check a plain password against a stored hash."""
    return password_hash.verify(plain_password, hashed_password)

"""Password hashing with PBKDF2-SHA256 from the standard library (no extra dependency).

Stored format: ``pbkdf2_sha256$<iterations>$<salt, base64>$<hash, base64>``.
Create one with ``python scripts/hash_password.py``.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import secrets

ALGORITHM = "pbkdf2_sha256"
ITERATIONS = 600_000
MIN_ITERATIONS = 100_000


def _b64(raw: bytes) -> str:
    return base64.b64encode(raw).decode("ascii")


def hash_password(password: str, *, iterations: int = ITERATIONS, salt: bytes | None = None) -> str:
    if not password:
        raise ValueError("Mật khẩu không được để trống")
    salt = salt or secrets.token_bytes(16)
    digest = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), salt, iterations)
    return f"{ALGORITHM}${iterations}${_b64(salt)}${_b64(digest)}"


def is_valid_hash(encoded: str) -> bool:
    try:
        algorithm, iterations, salt, digest = encoded.split("$")
        base64.b64decode(salt, validate=True)
        base64.b64decode(digest, validate=True)
        return algorithm == ALGORITHM and int(iterations) >= MIN_ITERATIONS
    except (ValueError, TypeError):
        return False


def verify_password(password: str, encoded: str | None) -> bool:
    if not encoded or not is_valid_hash(encoded):
        # Spend the same work as a real check, so a wrong user id is not faster than a wrong password.
        hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), b"0" * 16, ITERATIONS)
        return False
    _, iterations, salt, digest = encoded.split("$")
    candidate = hashlib.pbkdf2_hmac("sha256", password.encode("utf-8"), base64.b64decode(salt), int(iterations))
    return hmac.compare_digest(candidate, base64.b64decode(digest))

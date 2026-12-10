"""Argon2id password hashing.

Argon2id is the OWASP-recommended default. Parameters are tuned for a CPU-only
laptop (32 MiB, 2 iterations, 2 lanes) and are re-checked on login so hashes can
be upgraded without forcing a password reset.
"""

from __future__ import annotations

from argon2 import PasswordHasher as _Argon2PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from nexus_common.exceptions import ValidationError

MIN_PASSWORD_LENGTH = 12
MAX_PASSWORD_LENGTH = 128

#: Small denylist of very common passwords. Not a substitute for a breach
#: corpus, but it stops the most obvious weak choices in a demo/portfolio app.
_COMMON_PASSWORDS: frozenset[str] = frozenset(
    {
        "password",
        "password1",
        "password123",
        "password12345",
        "password1234",
        "123456789",
        "1234567890",
        "qwerty123456",
        "letmein12345",
        "admin1234567",
        "welcome12345",
        "changeme1234",
        "iloveyou1234",
        "nexusai12345",
    }
)


class PasswordHasher:
    """Thin wrapper around argon2-cffi with an explicit cost profile."""

    def __init__(
        self,
        *,
        time_cost: int = 2,
        memory_cost: int = 32 * 1024,
        parallelism: int = 2,
        hash_len: int = 32,
        salt_len: int = 16,
    ) -> None:
        self._hasher = _Argon2PasswordHasher(
            time_cost=time_cost,
            memory_cost=memory_cost,
            parallelism=parallelism,
            hash_len=hash_len,
            salt_len=salt_len,
        )

    def hash(self, password: str) -> str:
        if not password:
            raise ValidationError("Password must not be empty.")
        if len(password) > MAX_PASSWORD_LENGTH:
            raise ValidationError(
                f"Password must be at most {MAX_PASSWORD_LENGTH} characters long."
            )
        return self._hasher.hash(password)

    def verify(self, password: str, password_hash: str) -> bool:
        """Return ``True`` only for a valid password. Never raises on mismatch."""
        if not password or not password_hash:
            return False
        try:
            return self._hasher.verify(password_hash, password)
        except (VerifyMismatchError, VerificationError, InvalidHashError):
            return False

    def needs_rehash(self, password_hash: str) -> bool:
        try:
            return self._hasher.check_needs_rehash(password_hash)
        except InvalidHashError:
            return True


def validate_password_strength(password: str, *, email: str | None = None) -> None:
    """Enforce the password policy, raising :class:`ValidationError` on failure."""
    problems: list[str] = []
    if len(password) < MIN_PASSWORD_LENGTH:
        problems.append(f"must be at least {MIN_PASSWORD_LENGTH} characters long")
    if len(password) > MAX_PASSWORD_LENGTH:
        problems.append(f"must be at most {MAX_PASSWORD_LENGTH} characters long")
    if not any(char.islower() for char in password):
        problems.append("must contain a lowercase letter")
    if not any(char.isupper() for char in password):
        problems.append("must contain an uppercase letter")
    if not any(char.isdigit() for char in password):
        problems.append("must contain a digit")
    if password.lower() in _COMMON_PASSWORDS:
        problems.append("must not be a commonly used password")
    if email:
        local_part = email.split("@", 1)[0].lower()
        if len(local_part) >= 4 and local_part in password.lower():
            problems.append("must not contain your email address")

    if problems:
        raise ValidationError(
            "Password does not meet the security policy.",
            code="weak_password",
            details={"problems": problems},
        )


PASSWORD_POLICY_DESCRIPTION = (
    f"Passwords need at least {MIN_PASSWORD_LENGTH} characters, an uppercase letter, "
    "a lowercase letter and a digit, and must not be a common password."
)

_default_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    """Hash *password* with the process-wide hasher."""
    return _default_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    """Verify *password* against *password_hash*."""
    return _default_hasher.verify(password, password_hash)


def password_needs_rehash(password_hash: str) -> bool:
    return _default_hasher.needs_rehash(password_hash)


__all__ = [
    "MAX_PASSWORD_LENGTH",
    "MIN_PASSWORD_LENGTH",
    "PASSWORD_POLICY_DESCRIPTION",
    "PasswordHasher",
    "hash_password",
    "password_needs_rehash",
    "validate_password_strength",
    "verify_password",
]

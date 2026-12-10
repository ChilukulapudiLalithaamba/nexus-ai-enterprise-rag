"""JWT issuing and validation (HS256 by default, algorithm-confusion safe).

Access and refresh tokens share the same signature but carry a ``typ`` claim.
A refresh token can never be used as an access token and vice versa.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta
from typing import Any, Literal
from uuid import UUID

import jwt
from jwt.exceptions import ExpiredSignatureError, InvalidTokenError
from nexus_common.exceptions import AuthenticationError, ConfigurationError
from nexus_common.ids import is_uuid, new_uuid_str
from nexus_common.time import ensure_utc, utcnow

TokenType = Literal["access", "refresh"]
MIN_SECRET_LENGTH = 32
ALLOWED_ALGORITHMS = frozenset({"HS256", "HS384", "HS512"})


@dataclass(frozen=True)
class TokenPayload:
    """Decoded, validated token contents."""

    subject: UUID
    token_type: TokenType
    jti: str
    issued_at: int
    expires_at: int
    organization_id: UUID | None
    workspace_id: UUID | None
    role: str | None
    scopes: tuple[str, ...]

    @property
    def expires_at_seconds(self) -> int:
        return self.expires_at


@dataclass(frozen=True)
class IssuedToken:
    """A signed token and its metadata."""

    token: str
    payload: TokenPayload

    @property
    def expires_in(self) -> int:
        return max(0, self.payload.expires_at - self.payload.issued_at)


class JwtService:
    """Signs and validates tokens for one issuer/audience pair."""

    def __init__(
        self,
        secret: str,
        *,
        algorithm: str = "HS256",
        issuer: str = "nexus-ai",
        audience: str = "nexus-ai-api",
        access_ttl_minutes: int = 15,
        refresh_ttl_days: int = 7,
    ) -> None:
        if algorithm not in ALLOWED_ALGORITHMS:
            raise ConfigurationError(
                f"Unsupported JWT algorithm '{algorithm}'. Allowed: {sorted(ALLOWED_ALGORITHMS)}"
            )
        if len(secret) < MIN_SECRET_LENGTH:
            raise ConfigurationError(
                f"JWT secret must be at least {MIN_SECRET_LENGTH} characters long."
            )
        self._secret = secret
        self._algorithm = algorithm
        self._issuer = issuer
        self._audience = audience
        self._access_ttl = timedelta(minutes=access_ttl_minutes)
        self._refresh_ttl = timedelta(days=refresh_ttl_days)

    # ------------------------------------------------------------------ issue
    def create_access_token(
        self,
        *,
        subject: UUID,
        organization_id: UUID | None = None,
        workspace_id: UUID | None = None,
        role: str | None = None,
        scopes: tuple[str, ...] = (),
        ttl: timedelta | None = None,
    ) -> IssuedToken:
        return self._issue(
            subject=subject,
            token_type="access",
            organization_id=organization_id,
            workspace_id=workspace_id,
            role=role,
            scopes=scopes,
            ttl=ttl or self._access_ttl,
        )

    def create_refresh_token(
        self,
        *,
        subject: UUID,
        organization_id: UUID | None = None,
        workspace_id: UUID | None = None,
        role: str | None = None,
        ttl: timedelta | None = None,
    ) -> IssuedToken:
        return self._issue(
            subject=subject,
            token_type="refresh",
            organization_id=organization_id,
            workspace_id=workspace_id,
            role=role,
            scopes=(),
            ttl=ttl or self._refresh_ttl,
        )

    def _issue(
        self,
        *,
        subject: UUID,
        token_type: TokenType,
        organization_id: UUID | None,
        workspace_id: UUID | None,
        role: str | None,
        scopes: tuple[str, ...],
        ttl: timedelta,
    ) -> IssuedToken:
        issued = utcnow()
        expires = issued + ttl
        claims: dict[str, Any] = {
            "sub": str(subject),
            "typ": token_type,
            "jti": new_uuid_str(),
            "iat": int(issued.timestamp()),
            "exp": int(expires.timestamp()),
            "iss": self._issuer,
            "aud": self._audience,
            "org": str(organization_id) if organization_id else None,
            "ws": str(workspace_id) if workspace_id else None,
            "role": role,
            "scp": list(scopes),
        }
        token = jwt.encode(
            claims, self._secret, algorithm=self._algorithm, headers={"typ": "JWT"}
        )
        payload = TokenPayload(
            subject=subject,
            token_type=token_type,
            jti=claims["jti"],
            issued_at=claims["iat"],
            expires_at=claims["exp"],
            organization_id=organization_id,
            workspace_id=workspace_id,
            role=role,
            scopes=scopes,
        )
        return IssuedToken(token=token, payload=payload)

    # ----------------------------------------------------------------- verify
    def decode(self, token: str, *, expected_type: TokenType | None = None) -> TokenPayload:
        try:
            claims = jwt.decode(
                token,
                self._secret,
                algorithms=[self._algorithm],
                audience=self._audience,
                issuer=self._issuer,
                options={"require": ["exp", "iat", "sub", "typ", "jti"]},
                leeway=5,
            )
        except ExpiredSignatureError as exc:
            raise AuthenticationError(
                "The session token has expired.", code="token_expired"
            ) from exc
        except InvalidTokenError as exc:
            raise AuthenticationError("The session token is invalid.", code="token_invalid") from exc

        token_type = claims.get("typ")
        if token_type not in ("access", "refresh"):
            raise AuthenticationError("The session token has invalid claims.", code="token_invalid")
        if expected_type is not None and token_type != expected_type:
            raise AuthenticationError(
                f"The {token_type} token cannot be used here.", code="token_type_mismatch"
            )

        subject = claims.get("sub")
        if not is_uuid(subject):
            raise AuthenticationError("The session token is invalid.", code="token_invalid")

        def _uuid_claim(name: str) -> UUID | None:
            raw = claims.get(name)
            if not raw:
                return None
            if not is_uuid(raw):
                raise AuthenticationError(
                    "The session token is invalid.", code="token_invalid"
                )
            return UUID(str(raw))

        return TokenPayload(
            subject=UUID(str(subject)),
            token_type=token_type,
            jti=str(claims.get("jti")),
            issued_at=int(claims["iat"]),
            expires_at=int(claims["exp"]),
            organization_id=_uuid_claim("org"),
            workspace_id=_uuid_claim("ws"),
            role=claims.get("role"),
            scopes=tuple(claims.get("scp") or ()),
        )

    def decode_access_token(self, token: str) -> TokenPayload:
        return self.decode(token, expected_type="access")

    def decode_refresh_token(self, token: str) -> TokenPayload:
        return self.decode(token, expected_type="refresh")

    @staticmethod
    def expires_at_datetime(payload: TokenPayload):
        from datetime import UTC, datetime

        return datetime.fromtimestamp(payload.expires_at, tz=UTC)

    @staticmethod
    def now() -> int:
        return int(ensure_utc(utcnow()).timestamp())


__all__ = [
    "ALLOWED_ALGORITHMS",
    "MIN_SECRET_LENGTH",
    "IssuedToken",
    "JwtService",
    "TokenPayload",
    "TokenType",
]

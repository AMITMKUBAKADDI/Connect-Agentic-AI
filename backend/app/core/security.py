"""Supabase JWT verification supporting asymmetric JWKS (ES256/RS256) and HS256."""

from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from typing import Any
from uuid import UUID

import httpx
import jwt
from jwt import PyJWK, PyJWKSet

from app.core.config import Settings
from app.core.exceptions import AuthenticationError, ServiceUnavailableError

_ALLOWED_ASYMMETRIC_ALGS = {"RS256", "RS384", "RS512", "ES256", "ES384", "ES512", "EdDSA"}


@dataclass(frozen=True)
class AuthenticatedClaims:
    """Verified identity extracted strictly from a validated Supabase JWT."""

    user_id: UUID
    email: str | None
    role: str
    raw_claims: dict[str, Any]


class JWKSCache:
    """Thread-safe in-memory cache for Supabase Auth JWKS keys."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._keys: dict[str, PyJWK] = {}
        self._fetched_at: float = 0.0

    def _is_expired(self, ttl_seconds: int) -> bool:
        return (time.monotonic() - self._fetched_at) >= ttl_seconds

    def _refresh(self, jwks_url: str) -> None:
        with httpx.Client(timeout=8.0) as client:
            resp = client.get(jwks_url)
            resp.raise_for_status()
            data = resp.json()

        jwk_set = PyJWKSet.from_dict(data)
        self._keys = {
            key.key_id: key for key in jwk_set.keys if getattr(key, "key_id", None)
        }
        self._fetched_at = time.monotonic()

    def get_key(self, jwks_url: str, kid: str, ttl_seconds: int) -> PyJWK:
        with self._lock:
            if not self._keys or self._is_expired(ttl_seconds) or kid not in self._keys:
                self._refresh(jwks_url)
            if kid not in self._keys:
                raise AuthenticationError("Signing key for JWT was not found in JWKS.", code="UNKNOWN_KEY_ID")
            return self._keys[kid]

    def clear(self) -> None:
        with self._lock:
            self._keys.clear()
            self._fetched_at = 0.0


jwks_cache = JWKSCache()


def verify_supabase_jwt(token: str, settings: Settings) -> AuthenticatedClaims:
    """Validate signature, issuer, audience, and expiry of a Supabase access JWT."""
    if not token:
        raise AuthenticationError("Missing bearer token.", code="MISSING_TOKEN")

    if not settings.is_auth_configured:
        raise ServiceUnavailableError(
            "Supabase authentication settings are not configured on the backend.",
            code="AUTH_NOT_CONFIGURED",
        )

    try:
        header = jwt.get_unverified_header(token)
    except jwt.PyJWTError as exc:
        raise AuthenticationError("Malformed JWT header.", code="INVALID_TOKEN") from exc

    alg = str(header.get("alg", ""))
    issuer = settings.resolved_jwt_issuer
    audience = settings.supabase_jwt_audience

    try:
        if alg == "HS256":
            if not settings.supabase_jwt_secret:
                raise AuthenticationError(
                    "HS256 token rejected because SUPABASE_JWT_SECRET is not configured.",
                    code="UNSUPPORTED_ALG",
                )
            payload = jwt.decode(
                token,
                settings.supabase_jwt_secret,
                algorithms=["HS256"],
                audience=audience,
                issuer=issuer,
                options={"require": ["sub", "exp", "aud", "iss"]},
            )
        elif alg in _ALLOWED_ASYMMETRIC_ALGS:
            kid = header.get("kid")
            if not kid:
                raise AuthenticationError("JWT header is missing key id (kid).", code="INVALID_TOKEN")
            if not settings.jwks_url:
                raise ServiceUnavailableError("SUPABASE_URL is required for JWKS verification.")
            jwk = jwks_cache.get_key(settings.jwks_url, str(kid), settings.supabase_jwks_cache_ttl_seconds)
            payload = jwt.decode(
                token,
                jwk.key,
                algorithms=[alg],
                audience=audience,
                issuer=issuer,
                options={"require": ["sub", "exp", "aud", "iss"]},
            )
        else:
            raise AuthenticationError(f"Unsupported JWT algorithm: {alg}", code="UNSUPPORTED_ALG")
    except jwt.ExpiredSignatureError as exc:
        raise AuthenticationError("Authentication token has expired.", code="TOKEN_EXPIRED") from exc
    except jwt.InvalidIssuerError as exc:
        raise AuthenticationError("Invalid JWT issuer.", code="INVALID_ISSUER") from exc
    except jwt.InvalidAudienceError as exc:
        raise AuthenticationError("Invalid JWT audience.", code="INVALID_AUDIENCE") from exc
    except httpx.HTTPError as exc:
        raise ServiceUnavailableError("Could not fetch Supabase JWKS keys.", code="JWKS_FETCH_FAILED") from exc
    except jwt.PyJWTError as exc:
        raise AuthenticationError("Invalid authentication token.", code="INVALID_TOKEN") from exc

    sub = payload.get("sub")
    try:
        user_id = UUID(str(sub))
    except (ValueError, TypeError) as exc:
        raise AuthenticationError("JWT subject claim is not a valid UUID.", code="INVALID_SUB") from exc

    return AuthenticatedClaims(
        user_id=user_id,
        email=payload.get("email"),
        role=str(payload.get("role", "authenticated")),
        raw_claims=payload,
    )

"""Shared pytest fixtures for offline Phase 1A tests."""

from datetime import UTC, datetime, timedelta
from uuid import uuid4

import jwt
import pytest
from httpx import ASGITransport, AsyncClient

from app.core.config import Settings, get_settings
from app.core.security import jwks_cache
from app.main import create_app

TEST_JWT_SECRET = "test-only-hs256-secret-key-at-least-32-bytes!"
TEST_ISSUER = "https://example.supabase.co/auth/v1"
TEST_AUDIENCE = "authenticated"


def make_test_settings(**overrides) -> Settings:
    defaults = {
        "app_env": "test",
        "supabase_url": "https://example.supabase.co",
        "supabase_jwt_issuer": TEST_ISSUER,
        "supabase_jwt_audience": TEST_AUDIENCE,
        "supabase_jwt_secret": TEST_JWT_SECRET,
        "database_url": "",
    }
    defaults.update(overrides)
    return Settings(**defaults)


def make_hs256_token(
    *,
    user_id: str | None = None,
    email: str = "student@rvce.edu.in",
    issuer: str = TEST_ISSUER,
    audience: str = TEST_AUDIENCE,
    secret: str = TEST_JWT_SECRET,
    expires_delta: timedelta = timedelta(minutes=30),
) -> str:
    now = datetime.now(tz=UTC)
    payload = {
        "sub": user_id or str(uuid4()),
        "email": email,
        "role": "authenticated",
        "iss": issuer,
        "aud": audience,
        "iat": int(now.timestamp()),
        "exp": int((now + expires_delta).timestamp()),
    }
    return jwt.encode(payload, secret, algorithm="HS256")


@pytest.fixture(autouse=True)
def reset_caches():
    get_settings.cache_clear()
    jwks_cache.clear()
    yield
    get_settings.cache_clear()
    jwks_cache.clear()


@pytest.fixture
async def client():
    app = create_app()
    app.dependency_overrides[get_settings] = lambda: make_test_settings()
    transport = ASGITransport(app=app)
    async with AsyncClient(transport=transport, base_url="http://testserver") as ac:
        yield ac

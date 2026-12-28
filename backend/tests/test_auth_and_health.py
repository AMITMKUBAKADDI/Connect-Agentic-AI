"""Tests for health endpoints and strict Supabase JWT validation."""

from datetime import timedelta
from uuid import uuid4

import pytest

from app.core.exceptions import AuthenticationError
from app.core.security import verify_supabase_jwt
from tests.conftest import make_hs256_token, make_test_settings


async def test_health_liveness_ok(client):
    resp = await client.get("/health")
    assert resp.status_code == 200
    body = resp.json()
    assert body["status"] == "ok"
    assert "X-Request-ID" in resp.headers


async def test_health_readiness_when_db_unconfigured(client):
    resp = await client.get("/health/ready")
    assert resp.status_code == 503
    assert resp.json()["status"] == "not_ready"


async def test_protected_endpoint_rejects_missing_token(client):
    resp = await client.get("/api/v1/me")
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "MISSING_TOKEN"


async def test_protected_endpoint_rejects_expired_token(client):
    token = make_hs256_token(expires_delta=timedelta(minutes=-5))
    resp = await client.get("/api/v1/me", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "TOKEN_EXPIRED"


async def test_protected_endpoint_rejects_tampered_signature(client):
    token = make_hs256_token(secret="wrong-secret-key-that-is-also-32-bytes!!")
    resp = await client.get("/api/v1/me", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "INVALID_TOKEN"


async def test_protected_endpoint_rejects_wrong_issuer(client):
    token = make_hs256_token(issuer="https://evil.example.com/auth/v1")
    resp = await client.get("/api/v1/me", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "INVALID_ISSUER"


async def test_protected_endpoint_rejects_wrong_audience(client):
    token = make_hs256_token(audience="wrong-audience")
    resp = await client.get("/api/v1/me", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 401
    assert resp.json()["error"]["code"] == "INVALID_AUDIENCE"


def test_verify_valid_hs256_jwt_extracts_sub_uuid():
    expected_uid = uuid4()
    token = make_hs256_token(user_id=str(expected_uid), email="ananya@rvce.edu.in")
    claims = verify_supabase_jwt(token, make_test_settings())
    assert claims.user_id == expected_uid
    assert claims.email == "ananya@rvce.edu.in"


def test_verify_rejects_non_uuid_sub():
    token = make_hs256_token(user_id="not-a-uuid")
    with pytest.raises(AuthenticationError) as exc:
        verify_supabase_jwt(token, make_test_settings())
    assert exc.value.code == "INVALID_SUB"

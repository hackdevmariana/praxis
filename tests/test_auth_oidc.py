import time
from typing import cast

import jwt
import pytest
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt import PyJWKClient

from app.auth import (
    AuthError,
    AuthSettings,
    InMemoryApiKeyStore,
    authenticate_headers,
)
from app.context import ToolContext

COMPANY = "11111111-1111-4111-8111-111111111111"


@pytest.fixture()
def rsa_keys() -> tuple[rsa.RSAPrivateKey, str]:
    private = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    public_pem = (
        private.public_key()
        .public_bytes(serialization.Encoding.PEM, serialization.PublicFormat.SubjectPublicKeyInfo)
        .decode()
    )
    return private, public_pem


def _oidc_settings() -> AuthSettings:
    return AuthSettings(
        required=True,
        jwt_secret=None,
        oidc_issuer="https://issuer.example.com",
        oidc_audience="praxis-mcp",
        oidc_jwks_uri="https://issuer.example.com/jwks",
    )


def _token(private_key: rsa.RSAPrivateKey, **overrides: object) -> str:
    now = int(time.time())
    payload: dict[str, object] = {
        "sub": "user-oidc",
        "company_id": COMPANY,
        "role": "admin",
        "scopes": ["finance.read"],
        "iat": now,
        "exp": now + 600,
        "iss": "https://issuer.example.com",
        "aud": "praxis-mcp",
    }
    payload.update(overrides)
    return jwt.encode(payload, private_key, algorithm="RS256", headers={"kid": "kid-1"})


def _authenticate(
    token: str, settings: AuthSettings, monkeypatch: pytest.MonkeyPatch, key: rsa.RSAPrivateKey
) -> ToolContext:
    def _get_key(self: PyJWKClient, _token: str) -> object:
        class _Key:
            pass

        k = _Key()
        k.key = key.public_key()  # type: ignore[attr-defined]
        return k

    monkeypatch.setattr(PyJWKClient, "get_signing_key_from_jwt", _get_key)
    return authenticate_headers(
        {"authorization": f"Bearer {token}"},
        request_id="req-oidc",
        channel="http",
        settings=settings,
        api_key_store=InMemoryApiKeyStore(),
    )


def test_oidc_bearer_builds_trusted_context(
    monkeypatch: pytest.MonkeyPatch, rsa_keys: tuple[object, str]
) -> None:
    private = cast(rsa.RSAPrivateKey, rsa_keys[0])
    settings = _oidc_settings()
    ctx = _authenticate(_token(private), settings, monkeypatch, private)

    assert ctx.user_id == "user-oidc"
    assert ctx.company_id == COMPANY
    assert ctx.role == "admin"
    assert ctx.has_scope("finance.read")


def test_oidc_rejects_invalid_audience(
    monkeypatch: pytest.MonkeyPatch, rsa_keys: tuple[object, str]
) -> None:
    private = cast(rsa.RSAPrivateKey, rsa_keys[0])
    with pytest.raises(AuthError) as error:
        _authenticate(_token(private, aud="other"), _oidc_settings(), monkeypatch, private)
    assert error.value.code == "invalid_token"


def test_oidc_rejects_missing_tenant_claims(
    monkeypatch: pytest.MonkeyPatch, rsa_keys: tuple[object, str]
) -> None:
    private = cast(rsa.RSAPrivateKey, rsa_keys[0])
    bad = _token(private)
    payload = jwt.decode(bad, options={"verify_signature": False})
    payload.pop("company_id")
    token = jwt.encode(payload, private, algorithm="RS256", headers={"kid": "kid-1"})
    with pytest.raises(AuthError) as error:
        _authenticate(token, _oidc_settings(), monkeypatch, private)
    assert error.value.code == "invalid_token"

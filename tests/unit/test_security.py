"""Тесты JWT и bcrypt."""
from __future__ import annotations

import pytest

from app.adapters.auth.security import BcryptPasswordHasher, JwtService
from app.domain.exceptions import InvalidCredentials, InvalidParameters

SECRET = "unit-test-secret-key-0123456789-abcdef"


# ---------- JWT ----------
def test_jwt_roundtrip():
    service = JwtService(SECRET, "HS256", 60)
    payload = service.decode(service.create_access_token(user_id=42, role="admin"))
    assert (payload.user_id, payload.role) == (42, "admin")


def test_jwt_expired_token_rejected():
    service = JwtService(SECRET, "HS256", expire_minutes=-1)
    with pytest.raises(InvalidCredentials):
        service.decode(service.create_access_token(1, "client"))


def test_jwt_wrong_secret_rejected():
    token = JwtService(SECRET).create_access_token(1, "client")
    with pytest.raises(InvalidCredentials):
        JwtService("another-secret-key-0123456789-abcdef-xyz").decode(token)


@pytest.mark.parametrize("token", ["", "garbage", "a.b.c"])
def test_jwt_garbage_rejected(token):
    with pytest.raises(InvalidCredentials):
        JwtService(SECRET).decode(token)


def test_jwt_tampered_token_rejected():
    service = JwtService(SECRET)
    token = service.create_access_token(1, "client")
    head, body, signature = token.split(".")
    tampered = ".".join([head, body[:-2] + ("AA" if not body.endswith("AA") else "BB"), signature])
    with pytest.raises(InvalidCredentials):
        service.decode(tampered)


# ---------- bcrypt ----------
def test_bcrypt_hash_and_verify():
    hasher = BcryptPasswordHasher(rounds=4)  # 4 - минимум bcrypt, чтобы тест был быстрым
    hashed = hasher.hash("Password123")
    assert hashed != "Password123" and hashed.startswith("$2")
    assert hasher.verify("Password123", hashed) is True
    assert hasher.verify("wrong", hashed) is False


def test_bcrypt_salt_makes_hashes_different():
    hasher = BcryptPasswordHasher(rounds=4)
    assert hasher.hash("Password123") != hasher.hash("Password123")


def test_bcrypt_rejects_too_long_password():
    hasher = BcryptPasswordHasher(rounds=4)
    with pytest.raises(InvalidParameters):
        hasher.hash("x" * 73)
    assert hasher.verify("x" * 73, hasher.hash("short-password")) is False


def test_bcrypt_verify_with_broken_hash_returns_false():
    assert BcryptPasswordHasher(rounds=4).verify("Password123", "not-a-hash") is False



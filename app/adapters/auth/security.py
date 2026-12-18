"""Хеширование паролей (bcrypt) и JWT-токены (слой Adapters).

Настройки (секрет, срок жизни) передаются в конструктор снаружи:
этот модуль НЕ импортирует конфиг из infrastructure.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import bcrypt
import jwt

from app.domain.exceptions import InvalidCredentials, InvalidParameters
from app.domain.repositories import PasswordHasher

MAX_PASSWORD_BYTES = 72  # ограничение алгоритма bcrypt


class BcryptPasswordHasher(PasswordHasher):
    def __init__(self, rounds: int = 12) -> None:
        self._rounds = rounds

    def hash(self, plain_password: str) -> str:
        data = plain_password.encode("utf-8")
        if len(data) > MAX_PASSWORD_BYTES:
            raise InvalidParameters(f"Пароль слишком длинный (максимум {MAX_PASSWORD_BYTES} байт)")
        return bcrypt.hashpw(data, bcrypt.gensalt(rounds=self._rounds)).decode("ascii")

    def verify(self, plain_password: str, password_hash: str) -> bool:
        data = plain_password.encode("utf-8")
        if len(data) > MAX_PASSWORD_BYTES:
            return False
        try:
            return bcrypt.checkpw(data, password_hash.encode("ascii"))
        except ValueError:  # повреждённый хеш
            return False


@dataclass(frozen=True)
class TokenPayload:
    user_id: int
    role: str


class JwtService:
    def __init__(self, secret: str, algorithm: str = "HS256", expire_minutes: int = 60) -> None:
        self._secret = secret
        self._algorithm = algorithm
        self._expire = timedelta(minutes=expire_minutes)

    def create_access_token(self, user_id: int, role: str) -> str:
        now = datetime.now(timezone.utc)
        payload = {
            "sub": str(user_id),  # PyJWT требует, чтобы sub был строкой
            "role": role,
            "iat": now,
            "exp": now + self._expire,
        }
        return jwt.encode(payload, self._secret, algorithm=self._algorithm)

    def decode(self, token: str) -> TokenPayload:
        try:
            payload = jwt.decode(
                token,
                self._secret,
                algorithms=[self._algorithm],
                options={"require": ["exp", "sub"]},
            )
        except jwt.ExpiredSignatureError:
            raise InvalidCredentials("Срок действия токена истёк") from None
        except jwt.InvalidTokenError:
            raise InvalidCredentials("Недействительный токен") from None
        try:
            return TokenPayload(user_id=int(payload["sub"]), role=str(payload.get("role", "")))
        except (TypeError, ValueError):
            raise InvalidCredentials("Недействительный токен") from None



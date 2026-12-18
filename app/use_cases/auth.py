"""Регистрация и аутентификация (слой Use Cases)."""
from __future__ import annotations

from app.domain.entities.user import User
from app.domain.exceptions import EmailAlreadyExists, InvalidCredentials, InvalidParameters
from app.domain.repositories import PasswordHasher, UserRepository
from app.domain.value_objects import Role

MIN_PASSWORD_LENGTH = 8


class RegisterUser:
    def __init__(self, users: UserRepository, hasher: PasswordHasher) -> None:
        self._users = users
        self._hasher = hasher

    def execute(self, email: str, password: str, role: Role = Role.CLIENT) -> User:
        """Роль принимается только отсюда (seed-скрипт); из API всегда CLIENT."""
        email = email.strip().lower()
        if "@" not in email or len(email) < 3:
            raise InvalidParameters("Некорректный email")
        if len(password) < MIN_PASSWORD_LENGTH:
            raise InvalidParameters(f"Пароль должен быть не короче {MIN_PASSWORD_LENGTH} символов")
        if self._users.get_by_email(email) is not None:
            raise EmailAlreadyExists()

        user = User(email=email, password_hash=self._hasher.hash(password), role=role)
        return self._users.add(user)


class AuthenticateUser:
    def __init__(self, users: UserRepository, hasher: PasswordHasher) -> None:
        self._users = users
        self._hasher = hasher

    def execute(self, email: str, password: str) -> User:
        user = self._users.get_by_email(email.strip().lower())
        # Одинаковая ошибка для "нет пользователя" и "неверный пароль" - не раскрываем, что именно не так
        if user is None or not self._hasher.verify(password, user.password_hash):
            raise InvalidCredentials()
        return user



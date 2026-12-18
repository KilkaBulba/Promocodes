"""Сущность «Пользователь» (слой Domain)."""
from __future__ import annotations

from dataclasses import dataclass

from app.domain.value_objects import Role


@dataclass
class User:
    email: str
    password_hash: str
    role: Role = Role.CLIENT
    id: int | None = None

    def __post_init__(self) -> None:
        self.email = self.email.strip().lower()
        self.role = Role(self.role)

    def is_admin(self) -> bool:
        return self.role is Role.ADMIN



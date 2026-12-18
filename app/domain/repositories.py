"""Контракты хранения и внешних сервисов (слой Domain).

Только абстракции (ABC): реализации живут в adapters (БД, bcrypt) и в tests/fakes.py.
Use cases зависят только от этих интерфейсов.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from decimal import Decimal

from app.domain.entities.campaign import Campaign
from app.domain.entities.promo_code import PromoCode
from app.domain.entities.redemption import Redemption
from app.domain.entities.user import User
from app.domain.value_objects import CodeStatus


class UserRepository(ABC):
    @abstractmethod
    def add(self, user: User) -> User:
        """Сохраняет пользователя и возвращает его с присвоенным id."""

    @abstractmethod
    def get_by_id(self, user_id: int) -> User | None: ...

    @abstractmethod
    def get_by_email(self, email: str) -> User | None: ...


class CampaignRepository(ABC):
    @abstractmethod
    def add(self, campaign: Campaign) -> Campaign:
        """Сохраняет кампанию и возвращает её с присвоенным id."""

    @abstractmethod
    def get_by_id(self, campaign_id: int) -> Campaign | None: ...

    @abstractmethod
    def list_by_owner(self, owner_id: int) -> list[Campaign]: ...


class PromoCodeRepository(ABC):
    @abstractmethod
    def add_many(self, promo_codes: list[PromoCode]) -> list[PromoCode]:
        """Пакетно сохраняет коды. Если код уже существует - бросает CodeAlreadyExists."""

    @abstractmethod
    def get_by_id(self, promo_code_id: int) -> PromoCode | None: ...

    @abstractmethod
    def get_by_code(self, code: str, for_update: bool = False) -> PromoCode | None:
        """Ищет код по строке.

        for_update=True - блокирует строку до конца транзакции (SELECT ... FOR UPDATE).
        Именно так redeem защищён от двойной активации при параллельных запросах.
        """

    @abstractmethod
    def get_existing_codes(self, codes: list[str]) -> set[str]:
        """Какие из переданных кодов уже есть в хранилище (проверка коллизий)."""

    @abstractmethod
    def update(self, promo_code: PromoCode) -> None:
        """Сохраняет изменения сущности (статус, счётчик)."""

    @abstractmethod
    def list(
        self,
        campaign_id: int | None = None,
        status: CodeStatus | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[PromoCode]: ...

    # --- агрегаты для статистики ---
    @abstractmethod
    def count_by_status(self, campaign_id: int) -> dict[CodeStatus, int]: ...

    @abstractmethod
    def top_by_usage(self, campaign_id: int, limit: int = 5) -> list[PromoCode]: ...


class RedemptionRepository(ABC):
    @abstractmethod
    def add(self, redemption: Redemption) -> Redemption:
        """Сохраняет активацию и возвращает её с присвоенным id."""

    @abstractmethod
    def count_by_user_and_code(self, user_id: int, promo_code_id: int) -> int: ...

    @abstractmethod
    def get_by_order(self, promo_code_id: int, order_id: str) -> Redemption | None: ...

    # --- агрегаты для статистики ---
    @abstractmethod
    def count_by_campaign(self, campaign_id: int) -> int: ...

    @abstractmethod
    def sum_discount_by_campaign(self, campaign_id: int) -> Decimal: ...


class PasswordHasher(ABC):
    """Порт хеширования паролей. Реализация (bcrypt) - в adapters/auth/security.py."""

    @abstractmethod
    def hash(self, plain_password: str) -> str: ...

    @abstractmethod
    def verify(self, plain_password: str, password_hash: str) -> bool: ...



"""Главная сущность - промокод и его бизнес-правила (слой Domain)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from app.domain.exceptions import (
    CodeAlreadyRevoked,
    CodeExpired,
    CodeNotYetValid,
    CodeRevoked,
    InvalidParameters,
    MinOrderAmountNotMet,
    UsageLimitExceeded,
    UserLimitExceeded,
)
from app.domain.value_objects import (
    CodeStatus,
    Discount,
    ensure_aware,
    to_decimal,
)


@dataclass
class PromoCode:
    code: str
    campaign_id: int
    discount: Discount
    status: CodeStatus = CodeStatus.ACTIVE
    valid_from: datetime | None = None
    valid_until: datetime | None = None
    max_activations: int | None = None  # None = без ограничения
    per_user_limit: int | None = None  # None = без ограничения
    min_order_amount: Decimal = Decimal("0")
    usage_count: int = 0
    id: int | None = None

    def __post_init__(self) -> None:
        self.code = self.code.strip().upper()
        self.status = CodeStatus(self.status)
        self.min_order_amount = to_decimal(self.min_order_amount, "min_order_amount")
        ensure_aware(self.valid_from, "valid_from")
        ensure_aware(self.valid_until, "valid_until")

        if not self.code:
            raise InvalidParameters("Пустой промокод")
        if self.valid_from and self.valid_until and self.valid_until <= self.valid_from:
            raise InvalidParameters("valid_until должен быть позже valid_from")
        if self.max_activations is not None and self.max_activations < 1:
            raise InvalidParameters("max_activations должен быть >= 1")
        if self.per_user_limit is not None and self.per_user_limit < 1:
            raise InvalidParameters("per_user_limit должен быть >= 1")
        if self.min_order_amount < 0:
            raise InvalidParameters("min_order_amount не может быть отрицательным")
        if self.usage_count < 0:
            raise InvalidParameters("usage_count не может быть отрицательным")

    # --- Запросы состояния ---
    def is_expired(self, now: datetime) -> bool:
        return self.valid_until is not None and now > self.valid_until

    def is_not_yet_valid(self, now: datetime) -> bool:
        return self.valid_from is not None and now < self.valid_from

    def is_usage_limit_reached(self) -> bool:
        return self.max_activations is not None and self.usage_count >= self.max_activations

    # --- Бизнес-правила ---
    def check_available(self, now: datetime, user_redemptions: int) -> None:
        """Можно ли использовать код прямо сейчас (без учёта суммы заказа).

        user_redemptions - сколько раз этот пользователь уже активировал этот код.
        Бросает исключение из app.domain.exceptions, если код недоступен.
        """
        if self.status is CodeStatus.REVOKED:
            raise CodeRevoked()
        if self.is_not_yet_valid(now):
            raise CodeNotYetValid()
        if self.is_expired(now):
            raise CodeExpired()
        if self.status is CodeStatus.EXHAUSTED or self.is_usage_limit_reached():
            raise UsageLimitExceeded()
        if self.per_user_limit is not None and user_redemptions >= self.per_user_limit:
            raise UserLimitExceeded()

    def check_can_redeem(
        self,
        user_id: int,
        amount: Decimal | int | float | str,
        now: datetime,
        user_redemptions: int,
    ) -> None:
        """Проверяет все правила активации (код + сумма заказа), ничего не меняя."""
        amount = to_decimal(amount, "amount")
        if amount <= 0:
            raise InvalidParameters("Сумма заказа должна быть больше 0")

        self.check_available(now, user_redemptions)

        if amount < self.min_order_amount:
            raise MinOrderAmountNotMet(
                f"Минимальная сумма заказа для этого промокода: {self.min_order_amount}"
            )

    def calculate_discount(self, amount: Decimal | int | float | str) -> Decimal:
        return self.discount.calculate(amount)

    def activate(self) -> None:
        """Фиксирует одну активацию: +1 к счётчику, при достижении лимита -> EXHAUSTED."""
        if self.status is CodeStatus.REVOKED:
            raise CodeRevoked()
        if self.status is CodeStatus.EXHAUSTED or self.is_usage_limit_reached():
            raise UsageLimitExceeded()
        self.usage_count += 1
        if self.is_usage_limit_reached():
            self.status = CodeStatus.EXHAUSTED

    def revoke(self) -> None:
        if self.status is CodeStatus.REVOKED:
            raise CodeAlreadyRevoked()
        self.status = CodeStatus.REVOKED



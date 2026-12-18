"""Объекты-значения и перечисления (слой Domain, только стандартная библиотека)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import ROUND_HALF_UP, Decimal, InvalidOperation
from enum import Enum

from app.domain.exceptions import InvalidParameters

CENT = Decimal("0.01")


class DiscountType(str, Enum):
    PERCENT = "percent"
    FIXED = "fixed"


class CodeStatus(str, Enum):
    ACTIVE = "active"
    EXHAUSTED = "exhausted"
    REVOKED = "revoked"


class Role(str, Enum):
    ADMIN = "admin"
    CLIENT = "client"


def to_decimal(value: object, field: str = "value") -> Decimal:
    """Приводит число к Decimal (деньги не храним во float)."""
    if isinstance(value, bool):
        raise InvalidParameters(f"Поле «{field}» должно быть числом")
    if isinstance(value, Decimal):
        result = value
    else:
        try:
            result = Decimal(str(value))
        except (InvalidOperation, ValueError):
            raise InvalidParameters(f"Поле «{field}» должно быть числом") from None
    if not result.is_finite():
        raise InvalidParameters(f"Поле «{field}» должно быть конечным числом")
    return result


def ensure_aware(value: datetime | None, field: str) -> datetime | None:
    """Все даты в системе - с часовым поясом (UTC), иначе сравнения ломаются."""
    if value is not None and (value.tzinfo is None or value.utcoffset() is None):
        raise InvalidParameters(f"Поле «{field}» должно содержать часовой пояс")
    return value


@dataclass(frozen=True)
class Discount:
    """Скидка: процент (0 < v <= 100) или фиксированная сумма (v > 0)."""

    type: DiscountType
    value: Decimal

    def __post_init__(self) -> None:
        try:
            discount_type = DiscountType(self.type)
        except ValueError:
            raise InvalidParameters(f"Неизвестный тип скидки: {self.type!r}") from None
        value = to_decimal(self.value, "value")

        if discount_type is DiscountType.PERCENT:
            if not (Decimal(0) < value <= Decimal(100)):
                raise InvalidParameters("Процент скидки должен быть в диапазоне (0; 100]")
        elif value <= 0:
            raise InvalidParameters("Фиксированная скидка должна быть больше 0")

        # dataclass frozen -> присваиваем через object.__setattr__
        object.__setattr__(self, "type", discount_type)
        object.__setattr__(self, "value", value)

    def calculate(self, order_amount: Decimal | int | float | str) -> Decimal:
        """Сумма скидки для заказа. Никогда не больше суммы заказа."""
        amount = to_decimal(order_amount, "amount")
        if amount < 0:
            raise InvalidParameters("Сумма заказа не может быть отрицательной")

        if self.type is DiscountType.PERCENT:
            discount = (amount * self.value / Decimal(100)).quantize(CENT, rounding=ROUND_HALF_UP)
        else:
            discount = self.value.quantize(CENT, rounding=ROUND_HALF_UP)
        return min(discount, amount.quantize(CENT, rounding=ROUND_HALF_UP))



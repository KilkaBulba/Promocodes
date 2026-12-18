"""Общие мелочи для сценариев (слой Use Cases)."""
from __future__ import annotations

from collections.abc import Callable
from datetime import datetime, timezone
from decimal import ROUND_HALF_UP, Decimal

from app.domain.exceptions import InvalidParameters
from app.domain.value_objects import CENT, to_decimal

# Источник текущего времени. В тестах подставляется фиксированный.
NowProvider = Callable[[], datetime]

# Максимум, который влезает в NUMERIC(12, 2)
MAX_AMOUNT = Decimal("9999999999.99")


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def normalize_amount(value: object, field: str = "amount") -> Decimal:
    """Сумма заказа: > 0, не больше MAX_AMOUNT, округлена до копеек."""
    amount = to_decimal(value, field)
    if amount <= 0:
        raise InvalidParameters("Сумма заказа должна быть больше 0")
    if amount > MAX_AMOUNT:
        raise InvalidParameters("Слишком большая сумма заказа")
    return amount.quantize(CENT, rounding=ROUND_HALF_UP)



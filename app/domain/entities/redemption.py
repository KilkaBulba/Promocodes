"""Сущность «Активация» - неизменяемый факт применения промокода (слой Domain)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal


@dataclass(frozen=True)
class Redemption:
    promo_code_id: int
    user_id: int
    order_id: str
    order_amount: Decimal
    discount_amount: Decimal
    redeemed_at: datetime
    id: int | None = None



"""Проверка промокода без активации (слой Use Cases)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from app.domain.exceptions import CodeNotFound
from app.domain.repositories import PromoCodeRepository, RedemptionRepository
from app.domain.value_objects import CodeStatus, DiscountType
from app.use_cases.common import NowProvider, normalize_amount, utc_now


@dataclass(frozen=True)
class CodeValidation:
    code: str
    status: CodeStatus
    discount_type: DiscountType
    discount_value: Decimal
    valid_from: datetime | None
    valid_until: datetime | None
    min_order_amount: Decimal
    per_user_limit: int | None
    remaining_activations: int | None
    # заполнены только если передана сумма заказа
    discount_amount: Decimal | None = None
    final_amount: Decimal | None = None


class ValidateCode:
    def __init__(
        self,
        promo_codes: PromoCodeRepository,
        redemptions: RedemptionRepository,
        now_provider: NowProvider = utc_now,
    ) -> None:
        self._promo_codes = promo_codes
        self._redemptions = redemptions
        self._now = now_provider

    def execute(self, user_id: int, code: str, amount: Decimal | None = None) -> CodeValidation:
        """Ничего не меняет в БД. Если код применить нельзя - бросает доменную ошибку."""
        promo = self._promo_codes.get_by_code(code)
        if promo is None:
            raise CodeNotFound()

        used_by_user = self._redemptions.count_by_user_and_code(user_id, promo.id)
        now = self._now()

        discount_amount = final_amount = None
        if amount is None:
            promo.check_available(now, used_by_user)
        else:
            amount = normalize_amount(amount)
            promo.check_can_redeem(user_id, amount, now, used_by_user)
            discount_amount = promo.calculate_discount(amount)
            final_amount = amount - discount_amount

        remaining = None
        if promo.max_activations is not None:
            remaining = promo.max_activations - promo.usage_count

        return CodeValidation(
            code=promo.code,
            status=promo.status,
            discount_type=promo.discount.type,
            discount_value=promo.discount.value,
            valid_from=promo.valid_from,
            valid_until=promo.valid_until,
            min_order_amount=promo.min_order_amount,
            per_user_limit=promo.per_user_limit,
            remaining_activations=remaining,
            discount_amount=discount_amount,
            final_amount=final_amount,
        )



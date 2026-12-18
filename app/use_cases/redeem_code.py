"""Активация промокода - главный сценарий системы (слой Use Cases)."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from app.domain.entities.promo_code import PromoCode
from app.domain.entities.redemption import Redemption
from app.domain.exceptions import CodeNotFound, InvalidParameters, OrderAlreadyRedeemed
from app.domain.repositories import PromoCodeRepository, RedemptionRepository
from app.use_cases.common import NowProvider, normalize_amount, utc_now

MAX_ORDER_ID_LENGTH = 128


@dataclass(frozen=True)
class RedeemResult:
    redemption: Redemption
    promo_code: PromoCode
    discount_amount: Decimal
    final_amount: Decimal


class RedeemCode:
    def __init__(
        self,
        promo_codes: PromoCodeRepository,
        redemptions: RedemptionRepository,
        now_provider: NowProvider = utc_now,
    ) -> None:
        self._promo_codes = promo_codes
        self._redemptions = redemptions
        self._now = now_provider

    def execute(self, user_id: int, code: str, order_id: str, amount: Decimal | int | float | str) -> RedeemResult:
        """Активирует код. Вызывать внутри ОДНОЙ транзакции (её открывает/закрывает вызывающий).

        Строка кода блокируется (SELECT ... FOR UPDATE) до конца транзакции, поэтому
        параллельные активации одного кода выполняются строго по очереди и каждая
        видит актуальные usage_count и число активаций пользователя.
        """
        order_id = (order_id or "").strip()
        if not order_id or len(order_id) > MAX_ORDER_ID_LENGTH:
            raise InvalidParameters(f"order_id: от 1 до {MAX_ORDER_ID_LENGTH} символов")
        amount = normalize_amount(amount)

        promo = self._promo_codes.get_by_code(code, for_update=True)
        if promo is None:
            raise CodeNotFound()

        if self._redemptions.get_by_order(promo.id, order_id) is not None:
            raise OrderAlreadyRedeemed()

        now = self._now()
        used_by_user = self._redemptions.count_by_user_and_code(user_id, promo.id)
        promo.check_can_redeem(user_id, amount, now, used_by_user)

        discount_amount = promo.calculate_discount(amount)
        promo.activate()
        self._promo_codes.update(promo)

        redemption = self._redemptions.add(
            Redemption(
                promo_code_id=promo.id,
                user_id=user_id,
                order_id=order_id,
                order_amount=amount,
                discount_amount=discount_amount,
                redeemed_at=now,
            )
        )
        return RedeemResult(
            redemption=redemption,
            promo_code=promo,
            discount_amount=discount_amount,
            final_amount=amount - discount_amount,
        )



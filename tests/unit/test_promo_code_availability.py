"""Тесты PromoCode.check_available (проверка кода без суммы заказа)."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from app.domain.entities.promo_code import PromoCode
from app.domain.exceptions import (
    CodeExpired,
    CodeNotYetValid,
    CodeRevoked,
    UsageLimitExceeded,
    UserLimitExceeded,
)
from app.domain.value_objects import CodeStatus, Discount, DiscountType

NOW = datetime(2026, 6, 1, 12, 0, tzinfo=timezone.utc)


def make_code(**overrides) -> PromoCode:
    params = dict(code="X", campaign_id=1, discount=Discount(DiscountType.PERCENT, Decimal("10")))
    params.update(overrides)
    return PromoCode(**params)


def test_available_code_passes():
    make_code().check_available(NOW, user_redemptions=0)


def test_available_ignores_min_order_amount():
    make_code(min_order_amount=Decimal("999999")).check_available(NOW, user_redemptions=0)


@pytest.mark.parametrize(
    "overrides, error",
    [
        ({"status": CodeStatus.REVOKED}, CodeRevoked),
        ({"valid_from": NOW + timedelta(days=1)}, CodeNotYetValid),
        ({"valid_until": NOW - timedelta(days=1)}, CodeExpired),
        ({"status": CodeStatus.EXHAUSTED}, UsageLimitExceeded),
        ({"max_activations": 2, "usage_count": 2}, UsageLimitExceeded),
    ],
)
def test_unavailable_code_rejected(overrides, error):
    with pytest.raises(error):
        make_code(**overrides).check_available(NOW, user_redemptions=0)


def test_per_user_limit_reached():
    with pytest.raises(UserLimitExceeded):
        make_code(per_user_limit=1).check_available(NOW, user_redemptions=1)



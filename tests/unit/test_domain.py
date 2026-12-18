"""Юнит-тесты доменного слоя. Не требуют БД, Docker и сети."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from app.domain.entities.campaign import Campaign
from app.domain.entities.promo_code import PromoCode
from app.domain.entities.user import User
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
from app.domain.value_objects import CodeStatus, Discount, DiscountType, Role

NOW = datetime(2026, 6, 1, 12, 0, tzinfo=timezone.utc)
D = Decimal


def percent(value) -> Discount:
    return Discount(DiscountType.PERCENT, D(str(value)))


def fixed(value) -> Discount:
    return Discount(DiscountType.FIXED, D(str(value)))


def make_code(**overrides) -> PromoCode:
    params = dict(code="summer10", campaign_id=1, discount=percent(10))
    params.update(overrides)
    return PromoCode(**params)


# ---------- Discount ----------
@pytest.mark.parametrize(
    "discount, amount, expected",
    [
        (percent(10), "1000", "100.00"),
        (percent(15), "99.99", "15.00"),  # 14.9985 -> 15.00 (ROUND_HALF_UP)
        (percent(100), "250", "250.00"),
        (fixed(300), "1000", "300.00"),
        (fixed(300), "200", "200.00"),  # скидка не больше суммы заказа
    ],
)
def test_discount_calculation(discount, amount, expected):
    assert discount.calculate(D(amount)) == D(expected)


@pytest.mark.parametrize("value", [0, -5, 100.01, 150])
def test_percent_out_of_range_rejected(value):
    with pytest.raises(InvalidParameters):
        percent(value)


@pytest.mark.parametrize("value", [0, -1])
def test_fixed_must_be_positive(value):
    with pytest.raises(InvalidParameters):
        fixed(value)


def test_unknown_discount_type_rejected():
    with pytest.raises(InvalidParameters):
        Discount("bogus", D("5"))


def test_discount_rejects_negative_amount():
    with pytest.raises(InvalidParameters):
        percent(10).calculate(D("-1"))


# ---------- PromoCode: создание ----------
def test_code_is_normalized():
    assert make_code(code="  summer10 ").code == "SUMMER10"


def test_naive_datetime_rejected():
    with pytest.raises(InvalidParameters):
        make_code(valid_until=datetime(2030, 1, 1))  # без tzinfo


def test_valid_until_must_be_after_valid_from():
    with pytest.raises(InvalidParameters):
        make_code(valid_from=NOW, valid_until=NOW)


@pytest.mark.parametrize("field", ["max_activations", "per_user_limit"])
def test_limits_must_be_positive(field):
    with pytest.raises(InvalidParameters):
        make_code(**{field: 0})


# ---------- PromoCode: сроки ----------
def test_expiry_boundaries():
    code = make_code(valid_until=NOW)
    assert code.is_expired(NOW) is False  # ровно в момент окончания ещё действует
    assert code.is_expired(NOW + timedelta(seconds=1)) is True


def test_not_yet_valid():
    code = make_code(valid_from=NOW)
    assert code.is_not_yet_valid(NOW - timedelta(seconds=1)) is True
    assert code.is_not_yet_valid(NOW) is False


# ---------- PromoCode: check_can_redeem ----------
def check(code, amount="1000", now=NOW, user_redemptions=0):
    code.check_can_redeem(user_id=1, amount=D(amount), now=now, user_redemptions=user_redemptions)


def test_valid_code_passes():
    check(make_code())


def test_expired_code_rejected():
    with pytest.raises(CodeExpired):
        check(make_code(valid_until=NOW - timedelta(days=1)))


def test_not_yet_valid_code_rejected():
    with pytest.raises(CodeNotYetValid):
        check(make_code(valid_from=NOW + timedelta(days=1)))


def test_revoked_code_rejected():
    with pytest.raises(CodeRevoked):
        check(make_code(status=CodeStatus.REVOKED))


def test_exhausted_status_rejected():
    with pytest.raises(UsageLimitExceeded):
        check(make_code(status=CodeStatus.EXHAUSTED))


def test_usage_limit_reached_rejected_even_if_status_stale():
    with pytest.raises(UsageLimitExceeded):
        check(make_code(max_activations=3, usage_count=3))


def test_per_user_limit():
    code = make_code(per_user_limit=2)
    check(code, user_redemptions=1)
    with pytest.raises(UserLimitExceeded):
        check(code, user_redemptions=2)


def test_min_order_amount():
    code = make_code(min_order_amount=D("500"))
    check(code, amount="500")  # граница включается
    with pytest.raises(MinOrderAmountNotMet):
        check(code, amount="499.99")


@pytest.mark.parametrize("amount", ["0", "-10"])
def test_non_positive_amount_rejected(amount):
    with pytest.raises(InvalidParameters):
        check(make_code(), amount=amount)


# ---------- PromoCode: activate / revoke ----------
def test_activate_increments_and_exhausts_at_limit():
    code = make_code(max_activations=2)
    code.activate()
    assert (code.usage_count, code.status) == (1, CodeStatus.ACTIVE)
    code.activate()
    assert (code.usage_count, code.status) == (2, CodeStatus.EXHAUSTED)
    with pytest.raises(UsageLimitExceeded):
        code.activate()
    assert code.usage_count == 2  # счётчик не вырос


def test_activate_without_limit_never_exhausts():
    code = make_code()
    for _ in range(50):
        code.activate()
    assert code.usage_count == 50
    assert code.status is CodeStatus.ACTIVE


def test_cannot_activate_revoked():
    code = make_code(status=CodeStatus.REVOKED)
    with pytest.raises(CodeRevoked):
        code.activate()


def test_revoke_then_revoke_again_fails():
    code = make_code()
    code.revoke()
    assert code.status is CodeStatus.REVOKED
    with pytest.raises(CodeAlreadyRevoked):
        code.revoke()


def test_revoked_code_fails_redeem_check():
    code = make_code()
    code.revoke()
    with pytest.raises(CodeRevoked):
        check(code)


# ---------- Campaign ----------
def make_campaign(**overrides) -> Campaign:
    params = dict(name="Лето", owner_id=1, discount=percent(10))
    params.update(overrides)
    return Campaign(**params)


def test_campaign_valid():
    campaign = make_campaign(max_activations=5, per_user_limit=1, min_order_amount=D("100"))
    assert campaign.name == "Лето"


@pytest.mark.parametrize(
    "overrides",
    [
        {"name": "   "},
        {"name": "x" * 256},
        {"valid_from": NOW, "valid_until": NOW - timedelta(days=1)},
        {"max_activations": 0},
        {"per_user_limit": 0},
        {"max_activations": 2, "per_user_limit": 3},
        {"min_order_amount": D("-1")},
    ],
)
def test_campaign_invalid_params_rejected(overrides):
    with pytest.raises(InvalidParameters):
        make_campaign(**overrides)


def test_issue_code_copies_template():
    campaign = make_campaign(
        id=7,
        valid_until=NOW + timedelta(days=30),
        max_activations=5,
        per_user_limit=2,
        min_order_amount=D("100"),
    )
    code = campaign.issue_code("abc123")
    assert code.code == "ABC123"
    assert code.campaign_id == 7
    assert code.discount == campaign.discount
    assert code.valid_until == campaign.valid_until
    assert (code.max_activations, code.per_user_limit) == (5, 2)
    assert code.min_order_amount == D("100")
    assert code.status is CodeStatus.ACTIVE and code.usage_count == 0


def test_issue_code_requires_saved_campaign():
    with pytest.raises(InvalidParameters):
        make_campaign().issue_code("ABC")  # id ещё нет


# ---------- User ----------
def test_user_email_normalized_and_default_role():
    user = User(email="  Ivan@Example.COM ", password_hash="h")
    assert user.email == "ivan@example.com"
    assert user.role is Role.CLIENT
    assert user.is_admin() is False


def test_admin_role():
    assert User(email="a@b.c", password_hash="h", role=Role.ADMIN).is_admin() is True



"""Тесты сценариев на фейковых репозиториях (БД и Docker не нужны)."""
from __future__ import annotations

from datetime import timedelta
from decimal import Decimal

import pytest

from app.domain.exceptions import (
    CampaignAccessDenied,
    CampaignNotFound,
    CodeAlreadyExists,
    CodeAlreadyRevoked,
    CodeExpired,
    CodeNotFound,
    CodeRevoked,
    EmailAlreadyExists,
    InvalidCredentials,
    InvalidParameters,
    MinOrderAmountNotMet,
    OrderAlreadyRedeemed,
    UsageLimitExceeded,
    UserLimitExceeded,
)
from app.domain.value_objects import CodeStatus, DiscountType, Role
from app.use_cases.create_campaign import CreateCampaignCommand
from app.use_cases.generate_codes import ALPHABET
from tests.fakes import NOW, Env

D = Decimal
PASSWORD = "Password123"


# ---------- помощники ----------
def make_admin(env: Env, email: str = "admin@example.com"):
    return env.register_user.execute(email, PASSWORD, role=Role.ADMIN)


def make_client(env: Env, n: int = 1):
    return env.register_user.execute(f"client{n}@example.com", PASSWORD)


def make_campaign(env: Env, admin, **overrides):
    params = dict(name="Лето", discount_type=DiscountType.PERCENT, discount_value=D("10"))
    params.update(overrides)
    return env.create_campaign.execute(admin.id, CreateCampaignCommand(**params))


def issue_code(env: Env, admin, campaign, count: int = 1, **kwargs) -> str:
    codes = env.generate_codes.execute(admin.id, campaign.id, count, **kwargs)
    return codes[0].code


def redeem(env: Env, user, code: str, order_id: str = "order-1", amount: str = "1000"):
    return env.redeem_code.execute(user.id, code, order_id, D(amount))


def stored(env: Env, code: str):
    return env.promo_codes.get_by_code(code)


# ---------- регистрация и вход ----------
def test_register_creates_client_with_hashed_password():
    env = Env()
    user = env.register_user.execute("  Ivan@Example.com ", PASSWORD)
    assert user.id is not None and user.email == "ivan@example.com"
    assert user.role is Role.CLIENT
    assert user.password_hash != PASSWORD


def test_register_duplicate_email():
    env = Env()
    env.register_user.execute("a@example.com", PASSWORD)
    with pytest.raises(EmailAlreadyExists):
        env.register_user.execute("A@example.com", PASSWORD)


@pytest.mark.parametrize("email, password", [("no-at-sign", PASSWORD), ("a@example.com", "short")])
def test_register_invalid_input(email, password):
    with pytest.raises(InvalidParameters):
        Env().register_user.execute(email, password)


def test_authenticate_ok_and_failures():
    env = Env()
    user = env.register_user.execute("a@example.com", PASSWORD)
    assert env.authenticate_user.execute("A@Example.com", PASSWORD).id == user.id
    with pytest.raises(InvalidCredentials):
        env.authenticate_user.execute("a@example.com", "wrong-password")
    with pytest.raises(InvalidCredentials):
        env.authenticate_user.execute("nobody@example.com", PASSWORD)


# ---------- кампании ----------
def test_create_campaign_and_list_only_own():
    env = Env()
    admin1, admin2 = make_admin(env), make_admin(env, "admin2@example.com")
    make_campaign(env, admin1)
    make_campaign(env, admin2, name="Чужая")
    assert [c.name for c in env.list_campaigns.execute(admin1.id)] == ["Лето"]


def test_create_campaign_invalid_discount():
    env = Env()
    admin = make_admin(env)
    with pytest.raises(InvalidParameters):
        make_campaign(env, admin, discount_value=D("150"))


# ---------- генерация кодов ----------
def test_generate_codes_unique_and_in_alphabet():
    env = Env()
    admin = make_admin(env)
    campaign = make_campaign(env, admin, max_activations=3, per_user_limit=1, min_order_amount=D("100"))
    codes = env.generate_codes.execute(admin.id, campaign.id, 200, length=8)
    assert len(codes) == 200 and len({c.code for c in codes}) == 200
    assert all(len(c.code) == 8 and set(c.code) <= set(ALPHABET) for c in codes)
    assert all(c.id is not None and c.campaign_id == campaign.id for c in codes)
    first = codes[0]
    assert (first.max_activations, first.per_user_limit, first.min_order_amount) == (3, 1, D("100"))


def test_alphabet_has_no_ambiguous_characters():
    assert not set("01OI") & set(ALPHABET)


def test_generate_codes_with_prefix():
    env = Env()
    admin = make_admin(env)
    campaign = make_campaign(env, admin)
    codes = env.generate_codes.execute(admin.id, campaign.id, 3, length=6, prefix="summer")
    assert all(c.code.startswith("SUMMER-") and len(c.code) == len("SUMMER-") + 6 for c in codes)


@pytest.mark.parametrize(
    "kwargs",
    [{"count": 0}, {"count": 1001}, {"count": 1, "length": 3}, {"count": 1, "prefix": "bad prefix!"}],
)
def test_generate_codes_invalid_params(kwargs):
    env = Env()
    admin = make_admin(env)
    campaign = make_campaign(env, admin)
    with pytest.raises(InvalidParameters):
        env.generate_codes.execute(admin.id, campaign.id, **kwargs)


def test_generate_codes_campaign_checks():
    env = Env()
    admin, other = make_admin(env), make_admin(env, "other@example.com")
    campaign = make_campaign(env, admin)
    with pytest.raises(CampaignNotFound):
        env.generate_codes.execute(admin.id, 999, 1)
    with pytest.raises(CampaignAccessDenied):
        env.generate_codes.execute(other.id, campaign.id, 1)


def test_generate_codes_retries_on_collision():
    values = iter(["AAAAAA", "BBBBBB", "AAAAAA", "CCCCCC", "DDDDDD"])
    env = Env(random_part=lambda length: next(values))
    admin = make_admin(env)
    campaign = make_campaign(env, admin)
    assert [c.code for c in env.generate_codes.execute(admin.id, campaign.id, 1)] == ["AAAAAA"]
    # BBBBBB свободен, AAAAAA занят -> код CCCCCC подбирается со второй попытки
    assert [c.code for c in env.generate_codes.execute(admin.id, campaign.id, 2)] == ["BBBBBB", "CCCCCC"]


def test_generate_codes_gives_up_when_generator_is_stuck():
    env = Env(random_part=lambda length: "AAAAAA")
    admin = make_admin(env)
    campaign = make_campaign(env, admin)
    with pytest.raises(CodeAlreadyExists):
        env.generate_codes.execute(admin.id, campaign.id, 2)


# ---------- проверка кода ----------
def test_validate_does_not_change_state():
    env = Env()
    admin, client = make_admin(env), make_client(env)
    campaign = make_campaign(env, admin, max_activations=5)
    code = issue_code(env, admin, campaign)
    result = env.validate_code.execute(client.id, code.lower())
    assert result.code == code and result.remaining_activations == 5
    assert result.discount_amount is None
    assert stored(env, code).usage_count == 0
    assert env.redemptions.count_by_campaign(campaign.id) == 0


def test_validate_with_amount_returns_discount():
    env = Env()
    admin, client = make_admin(env), make_client(env)
    code = issue_code(env, admin, make_campaign(env, admin))
    result = env.validate_code.execute(client.id, code, D("200"))
    assert (result.discount_amount, result.final_amount) == (D("20.00"), D("180.00"))


def test_validate_failures():
    env = Env()
    admin, client = make_admin(env), make_client(env)
    campaign = make_campaign(env, admin, min_order_amount=D("500"), valid_until=NOW + timedelta(days=1))
    code = issue_code(env, admin, campaign)
    with pytest.raises(CodeNotFound):
        env.validate_code.execute(client.id, "NOPE")
    with pytest.raises(MinOrderAmountNotMet):
        env.validate_code.execute(client.id, code, D("100"))
    env.now = NOW + timedelta(days=2)
    with pytest.raises(CodeExpired):
        env.validate_code.execute(client.id, code)


def test_validate_respects_per_user_limit():
    env = Env()
    admin, client = make_admin(env), make_client(env)
    code = issue_code(env, admin, make_campaign(env, admin, per_user_limit=1))
    redeem(env, client, code)
    with pytest.raises(UserLimitExceeded):
        env.validate_code.execute(client.id, code)


# ---------- активация ----------
def test_redeem_success():
    env = Env()
    admin, client = make_admin(env), make_client(env)
    campaign = make_campaign(env, admin)
    code = issue_code(env, admin, campaign)

    result = redeem(env, client, code.lower(), amount="1000")  # регистр не важен

    assert (result.discount_amount, result.final_amount) == (D("100.00"), D("900.00"))
    assert result.redemption.id is not None and result.redemption.redeemed_at == NOW
    assert stored(env, code).usage_count == 1
    assert env.redemptions.count_by_user_and_code(client.id, result.promo_code.id) == 1


def test_redeem_rounds_amount_to_cents():
    env = Env()
    admin, client = make_admin(env), make_client(env)
    code = issue_code(env, admin, make_campaign(env, admin))
    result = redeem(env, client, code, amount="99.999")
    assert (result.redemption.order_amount, result.discount_amount) == (D("100.00"), D("10.00"))


def test_redeem_exhausts_code_at_limit():
    env = Env()
    admin = make_admin(env)
    code = issue_code(env, admin, make_campaign(env, admin, max_activations=2))
    c1, c2, c3 = (make_client(env, n) for n in (1, 2, 3))
    redeem(env, c1, code, "o-1")
    assert stored(env, code).status is CodeStatus.ACTIVE
    redeem(env, c2, code, "o-2")
    assert stored(env, code).status is CodeStatus.EXHAUSTED
    with pytest.raises(UsageLimitExceeded):
        redeem(env, c3, code, "o-3")
    assert stored(env, code).usage_count == 2


def test_redeem_per_user_limit():
    env = Env()
    admin, c1, c2 = make_admin(env), make_client(env, 1), make_client(env, 2)
    code = issue_code(env, admin, make_campaign(env, admin, per_user_limit=1))
    redeem(env, c1, code, "o-1")
    with pytest.raises(UserLimitExceeded):
        redeem(env, c1, code, "o-2")
    redeem(env, c2, code, "o-3")  # другому пользователю можно
    assert stored(env, code).usage_count == 2


def test_failed_redeem_changes_nothing():
    env = Env()
    admin, client = make_admin(env), make_client(env)
    campaign = make_campaign(env, admin, min_order_amount=D("500"))
    code = issue_code(env, admin, campaign)
    with pytest.raises(MinOrderAmountNotMet):
        redeem(env, client, code, amount="499.99")
    assert stored(env, code).usage_count == 0
    assert env.redemptions.count_by_campaign(campaign.id) == 0


def test_redeem_expired_code():
    env = Env()
    admin, client = make_admin(env), make_client(env)
    code = issue_code(env, admin, make_campaign(env, admin, valid_until=NOW + timedelta(days=10)))
    env.now = NOW + timedelta(days=11)
    with pytest.raises(CodeExpired):
        redeem(env, client, code)


def test_redeem_same_order_twice():
    env = Env()
    admin, client = make_admin(env), make_client(env)
    code = issue_code(env, admin, make_campaign(env, admin))
    redeem(env, client, code, "order-7")
    with pytest.raises(OrderAlreadyRedeemed):
        redeem(env, client, code, "order-7")
    assert stored(env, code).usage_count == 1


@pytest.mark.parametrize(
    "order_id, amount",
    [("", "100"), ("   ", "100"), ("x" * 129, "100"), ("o-1", "0"), ("o-1", "-5"), ("o-1", "99999999999")],
)
def test_redeem_invalid_input(order_id, amount):
    env = Env()
    admin, client = make_admin(env), make_client(env)
    code = issue_code(env, admin, make_campaign(env, admin))
    with pytest.raises(InvalidParameters):
        redeem(env, client, code, order_id, amount)


def test_redeem_unknown_code():
    env = Env()
    with pytest.raises(CodeNotFound):
        redeem(env, make_client(env), "NOPE")


# ---------- отзыв ----------
def test_revoke_then_redeem_fails():
    env = Env()
    admin, client = make_admin(env), make_client(env)
    campaign = make_campaign(env, admin)
    code = issue_code(env, admin, campaign)
    code_id = stored(env, code).id

    revoked = env.revoke_code.execute(admin.id, code_id)
    assert revoked.status is CodeStatus.REVOKED
    assert stored(env, code).status is CodeStatus.REVOKED
    with pytest.raises(CodeRevoked):
        redeem(env, client, code)


def test_revoke_keeps_usage_count():
    env = Env()
    admin, client = make_admin(env), make_client(env)
    code = issue_code(env, admin, make_campaign(env, admin))
    redeem(env, client, code)
    env.revoke_code.execute(admin.id, stored(env, code).id)
    assert stored(env, code).usage_count == 1


def test_revoke_errors():
    env = Env()
    admin, other = make_admin(env), make_admin(env, "other@example.com")
    code = issue_code(env, admin, make_campaign(env, admin))
    code_id = stored(env, code).id
    with pytest.raises(CodeNotFound):
        env.revoke_code.execute(admin.id, 999)
    with pytest.raises(CampaignAccessDenied):
        env.revoke_code.execute(other.id, code_id)
    env.revoke_code.execute(admin.id, code_id)
    with pytest.raises(CodeAlreadyRevoked):
        env.revoke_code.execute(admin.id, code_id)


# ---------- списки и статистика ----------
def test_list_promo_codes_filters_and_ownership():
    env = Env()
    admin, other = make_admin(env), make_admin(env, "other@example.com")
    campaign = make_campaign(env, admin)
    env.generate_codes.execute(admin.id, campaign.id, 3)
    first_id = env.promo_codes.list(campaign_id=campaign.id)[0].id
    env.revoke_code.execute(admin.id, first_id)

    assert len(env.list_promo_codes.execute(admin.id, campaign.id)) == 3
    revoked = env.list_promo_codes.execute(admin.id, campaign.id, status=CodeStatus.REVOKED)
    assert [p.id for p in revoked] == [first_id]
    assert len(env.list_promo_codes.execute(admin.id, campaign.id, limit=2)) == 2
    assert len(env.list_promo_codes.execute(admin.id, campaign.id, limit=2, offset=2)) == 1
    with pytest.raises(CampaignAccessDenied):
        env.list_promo_codes.execute(other.id, campaign.id)


def test_statistics():
    env = Env()
    admin = make_admin(env)
    campaign = make_campaign(env, admin, max_activations=2)
    codes = [p.code for p in env.generate_codes.execute(admin.id, campaign.id, 3)]
    c1, c2 = make_client(env, 1), make_client(env, 2)

    redeem(env, c1, codes[0], "o-1", "1000")  # скидка 100
    redeem(env, c2, codes[0], "o-2", "500")  # скидка 50, код исчерпан
    redeem(env, c1, codes[1], "o-3", "200")  # скидка 20
    env.revoke_code.execute(admin.id, env.promo_codes.get_by_code(codes[2]).id)

    stats = env.get_statistics.execute(admin.id, campaign.id)
    assert stats.total_codes == 3
    assert stats.codes_by_status == {CodeStatus.ACTIVE: 1, CodeStatus.EXHAUSTED: 1, CodeStatus.REVOKED: 1}
    assert stats.total_redemptions == 3
    assert stats.total_discount_amount == D("170.00")
    assert [(t.code, t.usage_count) for t in stats.top_codes] == [(codes[0], 2), (codes[1], 1)]


def test_statistics_of_empty_campaign_and_ownership():
    env = Env()
    admin, other = make_admin(env), make_admin(env, "other@example.com")
    campaign = make_campaign(env, admin)
    stats = env.get_statistics.execute(admin.id, campaign.id)
    assert stats.total_codes == 0 and stats.total_discount_amount == D("0")
    assert stats.codes_by_status == {CodeStatus.ACTIVE: 0, CodeStatus.EXHAUSTED: 0, CodeStatus.REVOKED: 0}
    with pytest.raises(CampaignAccessDenied):
        env.get_statistics.execute(other.id, campaign.id)



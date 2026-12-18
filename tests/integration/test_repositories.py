"""Проверка SQL-репозиториев на настоящем PostgreSQL."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from decimal import Decimal

import pytest

from app.adapters.db.repositories import (
    SqlAlchemyCampaignRepository,
    SqlAlchemyPromoCodeRepository,
    SqlAlchemyRedemptionRepository,
    SqlAlchemyUserRepository,
)
from app.domain.entities.campaign import Campaign
from app.domain.entities.promo_code import PromoCode
from app.domain.entities.redemption import Redemption
from app.domain.entities.user import User
from app.domain.exceptions import CodeAlreadyExists, EmailAlreadyExists, OrderAlreadyRedeemed
from app.domain.value_objects import CodeStatus, Discount, DiscountType, Role

D = Decimal
NOW = datetime.now(timezone.utc)


def seed(session, **campaign_overrides):
    """Администратор + клиент + кампания; возвращает (admin, client, campaign)."""
    users = SqlAlchemyUserRepository(session)
    admin = users.add(User(email="admin@example.com", password_hash="h", role=Role.ADMIN))
    client = users.add(User(email="client@example.com", password_hash="h"))
    params = dict(name="Лето", owner_id=admin.id, discount=Discount(DiscountType.PERCENT, D("10")))
    params.update(campaign_overrides)
    campaign = SqlAlchemyCampaignRepository(session).add(Campaign(**params))
    return admin, client, campaign


# ---------- пользователи ----------
def test_user_roundtrip_and_unique_email(session):
    users = SqlAlchemyUserRepository(session)
    user = users.add(User(email="Ivan@Example.com", password_hash="hash", role=Role.ADMIN))
    assert user.id is not None
    session.commit()

    found = users.get_by_email("IVAN@example.com")
    assert (found.id, found.email, found.role) == (user.id, "ivan@example.com", Role.ADMIN)
    assert users.get_by_id(user.id).email == "ivan@example.com"
    assert users.get_by_id(9999) is None and users.get_by_email("nobody@example.com") is None

    with pytest.raises(EmailAlreadyExists):
        users.add(User(email="ivan@example.com", password_hash="other"))
    session.rollback()


# ---------- кампании ----------
def test_campaign_roundtrip_and_list_by_owner(session):
    until = NOW + timedelta(days=30)
    admin, _, campaign = seed(
        session,
        discount=Discount(DiscountType.FIXED, D("250.50")),
        valid_until=until,
        max_activations=5,
        per_user_limit=2,
        min_order_amount=D("100"),
    )
    session.commit()

    repo = SqlAlchemyCampaignRepository(session)
    loaded = repo.get_by_id(campaign.id)
    assert loaded.discount == Discount(DiscountType.FIXED, D("250.50"))
    assert (loaded.max_activations, loaded.per_user_limit, loaded.min_order_amount) == (5, 2, D("100"))
    assert loaded.valid_until == until and loaded.valid_from is None
    assert [c.id for c in repo.list_by_owner(admin.id)] == [campaign.id]
    assert repo.list_by_owner(9999) == [] and repo.get_by_id(9999) is None


# ---------- промокоды ----------
def test_promo_code_add_get_update(session):
    _, _, campaign = seed(session)
    repo = SqlAlchemyPromoCodeRepository(session)
    codes = repo.add_many([campaign.issue_code("abc123"), campaign.issue_code("XYZ789")])
    assert all(c.id is not None for c in codes)
    session.commit()

    promo = repo.get_by_code("  abc123 ", for_update=True)  # регистр и пробелы не важны
    assert promo.code == "ABC123" and promo.status is CodeStatus.ACTIVE
    promo.activate()
    promo.revoke()
    repo.update(promo)
    session.commit()

    again = repo.get_by_id(promo.id)
    assert (again.usage_count, again.status) == (1, CodeStatus.REVOKED)
    assert repo.get_by_code("NOPE") is None
    assert repo.get_existing_codes(["abc123", "NOPE", "xyz789"]) == {"ABC123", "XYZ789"}
    assert repo.get_existing_codes([]) == set()


def test_promo_code_duplicate_rejected(session):
    _, _, campaign = seed(session)
    repo = SqlAlchemyPromoCodeRepository(session)
    repo.add_many([campaign.issue_code("DUPLICATE")])
    session.commit()
    with pytest.raises(CodeAlreadyExists):
        repo.add_many([campaign.issue_code("duplicate")])
    session.rollback()


def test_promo_code_list_filters_and_stats(session):
    _, _, campaign = seed(session)
    repo = SqlAlchemyPromoCodeRepository(session)
    codes = repo.add_many([campaign.issue_code(f"CODE{i}") for i in range(4)])

    codes[0].activate()
    codes[0].activate()
    codes[1].activate()
    codes[3].revoke()
    for entity in codes:
        repo.update(entity)
    session.commit()

    assert [c.code for c in repo.list(campaign_id=campaign.id)] == ["CODE0", "CODE1", "CODE2", "CODE3"]
    assert [c.code for c in repo.list(campaign_id=campaign.id, status=CodeStatus.REVOKED)] == ["CODE3"]
    assert [c.code for c in repo.list(campaign_id=campaign.id, limit=2, offset=1)] == ["CODE1", "CODE2"]
    assert repo.list(campaign_id=9999) == []
    assert repo.count_by_status(campaign.id) == {CodeStatus.ACTIVE: 3, CodeStatus.REVOKED: 1}
    assert [(c.code, c.usage_count) for c in repo.top_by_usage(campaign.id)] == [("CODE0", 2), ("CODE1", 1)]


# ---------- активации ----------
def test_redemption_repository(session):
    _, client, campaign = seed(session)
    promo_repo = SqlAlchemyPromoCodeRepository(session)
    promo = promo_repo.add_many([campaign.issue_code("PROMO")])[0]
    repo = SqlAlchemyRedemptionRepository(session)

    def redemption(order_id: str, discount: str) -> Redemption:
        return Redemption(promo.id, client.id, order_id, D("1000"), D(discount), NOW)

    first = repo.add(redemption("o-1", "100.00"))
    repo.add(redemption("o-2", "50.25"))
    session.commit()

    assert first.id is not None
    assert repo.count_by_user_and_code(client.id, promo.id) == 2
    assert repo.count_by_user_and_code(9999, promo.id) == 0
    assert repo.get_by_order(promo.id, "o-1").discount_amount == D("100.00")
    assert repo.get_by_order(promo.id, "nope") is None
    assert repo.count_by_campaign(campaign.id) == 2
    assert repo.sum_discount_by_campaign(campaign.id) == D("150.25")
    assert repo.count_by_campaign(9999) == 0 and repo.sum_discount_by_campaign(9999) == D("0")

    with pytest.raises(OrderAlreadyRedeemed):
        repo.add(redemption("o-1", "1.00"))
    session.rollback()



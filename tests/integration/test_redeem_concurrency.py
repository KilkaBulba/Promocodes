"""Главный тест защиты: параллельные активации не нарушают лимиты.

Каждый «запрос» - отдельный поток со своей сессией и своей транзакцией, как в боевом API.
Потоки стартуют одновременно (Barrier), поэтому без блокировки строки
(SELECT ... FOR UPDATE) лимиты были бы нарушены.
"""
from __future__ import annotations

import threading
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal

from sqlalchemy import text

from app.adapters.db.repositories import (
    SqlAlchemyCampaignRepository,
    SqlAlchemyPromoCodeRepository,
    SqlAlchemyRedemptionRepository,
    SqlAlchemyUserRepository,
)
from app.domain.entities.campaign import Campaign
from app.domain.entities.user import User
from app.domain.exceptions import DomainError
from app.domain.value_objects import CodeStatus, Discount, DiscountType, Role
from app.use_cases.redeem_code import RedeemCode

CODE = "RACE-TEST"


def prepare(session_factory, clients: int, **campaign_params) -> list[int]:
    """Создаёт администратора, клиентов, кампанию и один код. Возвращает id клиентов."""
    with session_factory() as session:
        users = SqlAlchemyUserRepository(session)
        admin = users.add(User(email="admin@example.com", password_hash="h", role=Role.ADMIN))
        client_ids = [users.add(User(email=f"c{i}@example.com", password_hash="h")).id for i in range(clients)]
        campaign = SqlAlchemyCampaignRepository(session).add(
            Campaign(
                name="Гонка",
                owner_id=admin.id,
                discount=Discount(DiscountType.PERCENT, Decimal("10")),
                **campaign_params,
            )
        )
        SqlAlchemyPromoCodeRepository(session).add_many([campaign.issue_code(CODE)])
        session.commit()
    return client_ids


def run_parallel(session_factory, jobs: list[tuple[int, str]]) -> list[str]:
    """jobs - список (user_id, order_id). Возвращает "ok" или код доменной ошибки для каждого."""
    barrier = threading.Barrier(len(jobs))

    def worker(user_id: int, order_id: str) -> str:
        barrier.wait(timeout=30)
        with session_factory() as session:
            use_case = RedeemCode(SqlAlchemyPromoCodeRepository(session), SqlAlchemyRedemptionRepository(session))
            try:
                use_case.execute(user_id=user_id, code=CODE, order_id=order_id, amount=Decimal("1000"))
                session.commit()
                return "ok"
            except DomainError as exc:
                session.rollback()
                return exc.code

    with ThreadPoolExecutor(max_workers=len(jobs)) as pool:
        futures = [pool.submit(worker, user_id, order_id) for user_id, order_id in jobs]
        return [future.result(timeout=120) for future in futures]


def db_state(session_factory) -> tuple[int, CodeStatus, int]:
    with session_factory() as session:
        promo = SqlAlchemyPromoCodeRepository(session).get_by_code(CODE)
        redemptions = session.execute(text("SELECT count(*) FROM redemptions")).scalar_one()
        return promo.usage_count, promo.status, redemptions


def test_parallel_redeem_never_exceeds_max_activations(session_factory):
    client_ids = prepare(session_factory, clients=20, max_activations=5)
    results = run_parallel(session_factory, [(cid, f"order-{cid}") for cid in client_ids])

    assert results.count("ok") == 5
    assert results.count("usage_limit_exceeded") == 15
    assert db_state(session_factory) == (5, CodeStatus.EXHAUSTED, 5)


def test_parallel_redeem_respects_per_user_limit(session_factory):
    (client_id,) = prepare(session_factory, clients=1, per_user_limit=2)
    results = run_parallel(session_factory, [(client_id, f"order-{i}") for i in range(10)])

    assert results.count("ok") == 2
    assert results.count("user_limit_exceeded") == 8
    assert db_state(session_factory) == (2, CodeStatus.ACTIVE, 2)


def test_parallel_redeem_of_same_order_applies_once(session_factory):
    (client_id,) = prepare(session_factory, clients=1)
    results = run_parallel(session_factory, [(client_id, "same-order")] * 8)

    assert results.count("ok") == 1
    assert results.count("order_already_redeemed") == 7
    assert db_state(session_factory) == (1, CodeStatus.ACTIVE, 1)



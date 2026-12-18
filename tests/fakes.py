"""Фейки для тестов: репозитории в памяти + готовое окружение со всеми сценариями.

Фейки ведут себя как БД: хранят КОПИИ сущностей и отдают копии, поэтому
изменение объекта без вызова update() ничего не сохраняет.
"""
from __future__ import annotations

import copy
import dataclasses
from datetime import datetime, timezone
from decimal import Decimal

from app.domain.entities.campaign import Campaign
from app.domain.entities.promo_code import PromoCode
from app.domain.entities.redemption import Redemption
from app.domain.entities.user import User
from app.domain.exceptions import (
    CodeAlreadyExists,
    CodeNotFound,
    EmailAlreadyExists,
    OrderAlreadyRedeemed,
)
from app.domain.repositories import (
    CampaignRepository,
    PasswordHasher,
    PromoCodeRepository,
    RedemptionRepository,
    UserRepository,
)
from app.domain.value_objects import CodeStatus
from app.use_cases.auth import AuthenticateUser, RegisterUser
from app.use_cases.create_campaign import CreateCampaign
from app.use_cases.generate_codes import GenerateCodes
from app.use_cases.get_statistics import GetStatistics
from app.use_cases.queries import ListCampaigns, ListPromoCodes
from app.use_cases.redeem_code import RedeemCode
from app.use_cases.revoke_code import RevokeCode
from app.use_cases.validate_code import ValidateCode

NOW = datetime(2026, 6, 1, 12, 0, tzinfo=timezone.utc)


class FakePasswordHasher(PasswordHasher):
    def hash(self, plain_password: str) -> str:
        return "hashed::" + plain_password

    def verify(self, plain_password: str, password_hash: str) -> bool:
        return password_hash == "hashed::" + plain_password


class InMemoryUserRepository(UserRepository):
    def __init__(self) -> None:
        self._items: dict[int, User] = {}
        self._next_id = 1

    def add(self, user: User) -> User:
        if self.get_by_email(user.email) is not None:
            raise EmailAlreadyExists()
        stored = copy.deepcopy(user)
        stored.id = self._next_id
        self._next_id += 1
        self._items[stored.id] = stored
        user.id = stored.id
        return user

    def get_by_id(self, user_id: int) -> User | None:
        item = self._items.get(user_id)
        return copy.deepcopy(item) if item else None

    def get_by_email(self, email: str) -> User | None:
        email = email.strip().lower()
        for item in self._items.values():
            if item.email == email:
                return copy.deepcopy(item)
        return None


class InMemoryCampaignRepository(CampaignRepository):
    def __init__(self) -> None:
        self._items: dict[int, Campaign] = {}
        self._next_id = 1

    def add(self, campaign: Campaign) -> Campaign:
        stored = copy.deepcopy(campaign)
        stored.id = self._next_id
        self._next_id += 1
        self._items[stored.id] = stored
        campaign.id = stored.id
        return campaign

    def get_by_id(self, campaign_id: int) -> Campaign | None:
        item = self._items.get(campaign_id)
        return copy.deepcopy(item) if item else None

    def list_by_owner(self, owner_id: int) -> list[Campaign]:
        return [copy.deepcopy(c) for c in self._items.values() if c.owner_id == owner_id]


class InMemoryPromoCodeRepository(PromoCodeRepository):
    def __init__(self) -> None:
        self._items: dict[int, PromoCode] = {}
        self._next_id = 1

    def add_many(self, promo_codes: list[PromoCode]) -> list[PromoCode]:
        new_codes = [p.code for p in promo_codes]
        if len(set(new_codes)) != len(new_codes) or self.get_existing_codes(new_codes):
            raise CodeAlreadyExists()  # всё или ничего, как в транзакции
        for entity in promo_codes:
            stored = copy.deepcopy(entity)
            stored.id = self._next_id
            self._next_id += 1
            self._items[stored.id] = stored
            entity.id = stored.id
        return promo_codes

    def get_by_id(self, promo_code_id: int) -> PromoCode | None:
        item = self._items.get(promo_code_id)
        return copy.deepcopy(item) if item else None

    def get_by_code(self, code: str, for_update: bool = False) -> PromoCode | None:
        code = code.strip().upper()
        for item in self._items.values():
            if item.code == code:
                return copy.deepcopy(item)
        return None

    def get_existing_codes(self, codes: list[str]) -> set[str]:
        wanted = {c.strip().upper() for c in codes}
        return {item.code for item in self._items.values() if item.code in wanted}

    def update(self, promo_code: PromoCode) -> None:
        if promo_code.id not in self._items:
            raise CodeNotFound()
        self._items[promo_code.id] = copy.deepcopy(promo_code)

    def list(
        self,
        campaign_id: int | None = None,
        status: CodeStatus | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[PromoCode]:
        items = [
            i
            for i in sorted(self._items.values(), key=lambda p: p.id)
            if (campaign_id is None or i.campaign_id == campaign_id) and (status is None or i.status is status)
        ]
        return [copy.deepcopy(i) for i in items[offset : offset + limit]]

    def count_by_status(self, campaign_id: int) -> dict[CodeStatus, int]:
        result: dict[CodeStatus, int] = {}
        for item in self._items.values():
            if item.campaign_id == campaign_id:
                result[item.status] = result.get(item.status, 0) + 1
        return result

    def top_by_usage(self, campaign_id: int, limit: int = 5) -> list[PromoCode]:
        items = [i for i in self._items.values() if i.campaign_id == campaign_id and i.usage_count > 0]
        items.sort(key=lambda p: (-p.usage_count, p.id))
        return [copy.deepcopy(i) for i in items[:limit]]


class InMemoryRedemptionRepository(RedemptionRepository):
    def __init__(self, promo_codes: InMemoryPromoCodeRepository) -> None:
        self._promo_codes = promo_codes
        self._items: list[Redemption] = []
        self._next_id = 1

    def add(self, redemption: Redemption) -> Redemption:
        if self.get_by_order(redemption.promo_code_id, redemption.order_id) is not None:
            raise OrderAlreadyRedeemed()
        stored = dataclasses.replace(redemption, id=self._next_id)
        self._next_id += 1
        self._items.append(stored)
        return stored

    def count_by_user_and_code(self, user_id: int, promo_code_id: int) -> int:
        return sum(1 for r in self._items if r.user_id == user_id and r.promo_code_id == promo_code_id)

    def get_by_order(self, promo_code_id: int, order_id: str) -> Redemption | None:
        for r in self._items:
            if r.promo_code_id == promo_code_id and r.order_id == order_id:
                return r
        return None

    def _of_campaign(self, campaign_id: int) -> list[Redemption]:
        return [r for r in self._items if self._promo_codes._items[r.promo_code_id].campaign_id == campaign_id]

    def count_by_campaign(self, campaign_id: int) -> int:
        return len(self._of_campaign(campaign_id))

    def sum_discount_by_campaign(self, campaign_id: int) -> Decimal:
        return sum((r.discount_amount for r in self._of_campaign(campaign_id)), Decimal("0"))


class Env:
    """Всё окружение для тестов: репозитории в памяти + собранные сценарии.

    env.now можно менять - время в сценариях сдвинется.
    """

    def __init__(self, now: datetime = NOW, random_part=None) -> None:
        self.now = now
        self.hasher = FakePasswordHasher()
        self.users = InMemoryUserRepository()
        self.campaigns = InMemoryCampaignRepository()
        self.promo_codes = InMemoryPromoCodeRepository()
        self.redemptions = InMemoryRedemptionRepository(self.promo_codes)

        clock = self._clock
        self.register_user = RegisterUser(self.users, self.hasher)
        self.authenticate_user = AuthenticateUser(self.users, self.hasher)
        self.create_campaign = CreateCampaign(self.campaigns)
        self.list_campaigns = ListCampaigns(self.campaigns)
        if random_part is None:
            self.generate_codes = GenerateCodes(self.campaigns, self.promo_codes)
        else:
            self.generate_codes = GenerateCodes(self.campaigns, self.promo_codes, random_part)
        self.list_promo_codes = ListPromoCodes(self.campaigns, self.promo_codes)
        self.validate_code = ValidateCode(self.promo_codes, self.redemptions, now_provider=clock)
        self.redeem_code = RedeemCode(self.promo_codes, self.redemptions, now_provider=clock)
        self.revoke_code = RevokeCode(self.promo_codes, self.campaigns)
        self.get_statistics = GetStatistics(self.campaigns, self.promo_codes, self.redemptions)

    def _clock(self) -> datetime:
        return self.now



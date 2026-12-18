"""Отзыв промокода (слой Use Cases)."""
from __future__ import annotations

from app.domain.entities.promo_code import PromoCode
from app.domain.exceptions import CodeNotFound
from app.domain.repositories import CampaignRepository, PromoCodeRepository
from app.use_cases.queries import get_owned_campaign


class RevokeCode:
    def __init__(self, promo_codes: PromoCodeRepository, campaigns: CampaignRepository) -> None:
        self._promo_codes = promo_codes
        self._campaigns = campaigns

    def execute(self, owner_id: int, promo_code_id: int) -> PromoCode:
        found = self._promo_codes.get_by_id(promo_code_id)
        if found is None:
            raise CodeNotFound()
        get_owned_campaign(self._campaigns, found.campaign_id, owner_id)

        # Перечитываем код с блокировкой: иначе параллельная активация
        # могла бы потеряться (счётчик перезаписался бы устаревшим значением).
        promo = self._promo_codes.get_by_code(found.code, for_update=True)
        if promo is None:
            raise CodeNotFound()

        promo.revoke()
        self._promo_codes.update(promo)
        return promo



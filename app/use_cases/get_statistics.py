"""Статистика по кампании (слой Use Cases)."""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

from app.domain.repositories import CampaignRepository, PromoCodeRepository, RedemptionRepository
from app.domain.value_objects import CodeStatus
from app.use_cases.queries import get_owned_campaign

TOP_CODES_LIMIT = 5


@dataclass(frozen=True)
class TopCode:
    code: str
    usage_count: int


@dataclass(frozen=True)
class CampaignStatistics:
    campaign_id: int
    total_codes: int
    codes_by_status: dict[CodeStatus, int]
    total_redemptions: int
    total_discount_amount: Decimal
    top_codes: list[TopCode]


class GetStatistics:
    def __init__(
        self,
        campaigns: CampaignRepository,
        promo_codes: PromoCodeRepository,
        redemptions: RedemptionRepository,
    ) -> None:
        self._campaigns = campaigns
        self._promo_codes = promo_codes
        self._redemptions = redemptions

    def execute(self, owner_id: int, campaign_id: int) -> CampaignStatistics:
        get_owned_campaign(self._campaigns, campaign_id, owner_id)

        counted = self._promo_codes.count_by_status(campaign_id)
        by_status = {status: counted.get(status, 0) for status in CodeStatus}  # нули тоже показываем
        top = self._promo_codes.top_by_usage(campaign_id, limit=TOP_CODES_LIMIT)

        return CampaignStatistics(
            campaign_id=campaign_id,
            total_codes=sum(by_status.values()),
            codes_by_status=by_status,
            total_redemptions=self._redemptions.count_by_campaign(campaign_id),
            total_discount_amount=self._redemptions.sum_discount_by_campaign(campaign_id),
            top_codes=[TopCode(code=p.code, usage_count=p.usage_count) for p in top],
        )



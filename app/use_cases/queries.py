"""Сценарии чтения: списки кампаний и промокодов (слой Use Cases)."""
from __future__ import annotations

from app.domain.entities.campaign import Campaign
from app.domain.entities.promo_code import PromoCode
from app.domain.exceptions import CampaignAccessDenied, CampaignNotFound
from app.domain.repositories import CampaignRepository, PromoCodeRepository
from app.domain.value_objects import CodeStatus


def get_owned_campaign(campaigns: CampaignRepository, campaign_id: int, owner_id: int) -> Campaign:
    """Кампания должна существовать и принадлежать этому администратору."""
    campaign = campaigns.get_by_id(campaign_id)
    if campaign is None:
        raise CampaignNotFound()
    if campaign.owner_id != owner_id:
        raise CampaignAccessDenied()
    return campaign


class ListCampaigns:
    def __init__(self, campaigns: CampaignRepository) -> None:
        self._campaigns = campaigns

    def execute(self, owner_id: int) -> list[Campaign]:
        return self._campaigns.list_by_owner(owner_id)


class ListPromoCodes:
    def __init__(self, campaigns: CampaignRepository, promo_codes: PromoCodeRepository) -> None:
        self._campaigns = campaigns
        self._promo_codes = promo_codes

    def execute(
        self,
        owner_id: int,
        campaign_id: int,
        status: CodeStatus | None = None,
        limit: int = 50,
        offset: int = 0,
    ) -> list[PromoCode]:
        get_owned_campaign(self._campaigns, campaign_id, owner_id)
        return self._promo_codes.list(campaign_id=campaign_id, status=status, limit=limit, offset=offset)



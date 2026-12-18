"""Создание кампании (слой Use Cases)."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from decimal import Decimal

from app.domain.entities.campaign import Campaign
from app.domain.repositories import CampaignRepository
from app.domain.value_objects import Discount, DiscountType


@dataclass(frozen=True)
class CreateCampaignCommand:
    name: str
    discount_type: DiscountType
    discount_value: Decimal
    valid_from: datetime | None = None
    valid_until: datetime | None = None
    max_activations: int | None = None
    per_user_limit: int | None = None
    min_order_amount: Decimal = Decimal("0")


class CreateCampaign:
    def __init__(self, campaigns: CampaignRepository) -> None:
        self._campaigns = campaigns

    def execute(self, owner_id: int, command: CreateCampaignCommand) -> Campaign:
        # Все проверки параметров выполняют Discount и Campaign (InvalidParameters)
        campaign = Campaign(
            name=command.name,
            owner_id=owner_id,
            discount=Discount(command.discount_type, command.discount_value),
            valid_from=command.valid_from,
            valid_until=command.valid_until,
            max_activations=command.max_activations,
            per_user_limit=command.per_user_limit,
            min_order_amount=command.min_order_amount,
        )
        return self._campaigns.add(campaign)



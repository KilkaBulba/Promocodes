"""Эндпоинты кампаний и генерации кодов - только для администраторов (слой Adapters)."""
from fastapi import APIRouter, Depends

from app.adapters.api.dependencies import (
    get_campaign_statistics,
    get_create_campaign,
    get_generate_codes,
    get_list_campaigns,
    require_admin,
)
from app.adapters.api.schemas import (
    CampaignCreate,
    CampaignResponse,
    GenerateCodesRequest,
    PromoCodeResponse,
    StatisticsResponse,
)
from app.domain.entities.user import User
from app.use_cases.create_campaign import CreateCampaign, CreateCampaignCommand
from app.use_cases.generate_codes import GenerateCodes
from app.use_cases.get_statistics import GetStatistics
from app.use_cases.queries import ListCampaigns

router = APIRouter(prefix="/campaigns", tags=["campaigns"])


@router.post("", response_model=CampaignResponse, status_code=201, summary="Создать кампанию")
def create_campaign(
    body: CampaignCreate,
    admin: User = Depends(require_admin),
    use_case: CreateCampaign = Depends(get_create_campaign),
):
    campaign = use_case.execute(owner_id=admin.id, command=CreateCampaignCommand(**body.model_dump()))
    return CampaignResponse.from_entity(campaign)


@router.get("", response_model=list[CampaignResponse], summary="Мои кампании")
def list_campaigns(
    admin: User = Depends(require_admin),
    use_case: ListCampaigns = Depends(get_list_campaigns),
):
    return [CampaignResponse.from_entity(c) for c in use_case.execute(owner_id=admin.id)]


@router.post(
    "/{campaign_id}/codes",
    response_model=list[PromoCodeResponse],
    status_code=201,
    summary="Сгенерировать промокоды для кампании",
)
def generate_codes(
    campaign_id: int,
    body: GenerateCodesRequest,
    admin: User = Depends(require_admin),
    use_case: GenerateCodes = Depends(get_generate_codes),
):
    codes = use_case.execute(
        owner_id=admin.id,
        campaign_id=campaign_id,
        count=body.count,
        length=body.length,
        prefix=body.prefix,
    )
    return [PromoCodeResponse.from_entity(c) for c in codes]


@router.get("/{campaign_id}/stats", response_model=StatisticsResponse, summary="Статистика кампании")
def campaign_statistics(
    campaign_id: int,
    admin: User = Depends(require_admin),
    use_case: GetStatistics = Depends(get_campaign_statistics),
):
    return StatisticsResponse.from_result(use_case.execute(owner_id=admin.id, campaign_id=campaign_id))



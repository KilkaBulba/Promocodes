"""Эндпоинты промокодов (слой Adapters)."""
from decimal import Decimal

from fastapi import APIRouter, Depends, Query

from app.adapters.api.dependencies import (
    get_current_user,
    get_list_promo_codes,
    get_redeem_code,
    get_revoke_code,
    get_validate_code,
    require_admin,
)
from app.adapters.api.schemas import (
    PromoCodeResponse,
    RedeemRequest,
    RedeemResponse,
    ValidateResponse,
)
from app.domain.entities.user import User
from app.domain.value_objects import CodeStatus
from app.use_cases.queries import ListPromoCodes
from app.use_cases.redeem_code import RedeemCode
from app.use_cases.revoke_code import RevokeCode
from app.use_cases.validate_code import ValidateCode

router = APIRouter(prefix="/promo-codes", tags=["promo-codes"])


@router.get("", response_model=list[PromoCodeResponse], summary="Список кодов кампании (админ)")
def list_promo_codes(
    campaign_id: int = Query(description="Кампания, чьи коды нужны"),
    status: CodeStatus | None = Query(default=None, description="Фильтр по статусу"),
    limit: int = Query(default=50, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    admin: User = Depends(require_admin),
    use_case: ListPromoCodes = Depends(get_list_promo_codes),
):
    codes = use_case.execute(
        owner_id=admin.id, campaign_id=campaign_id, status=status, limit=limit, offset=offset
    )
    return [PromoCodeResponse.from_entity(c) for c in codes]


@router.get("/{code}", response_model=ValidateResponse, summary="Проверить код (без активации)")
def validate_code(
    code: str,
    amount: Decimal | None = Query(default=None, gt=0, description="Сумма заказа - тогда вернётся размер скидки"),
    user: User = Depends(get_current_user),
    use_case: ValidateCode = Depends(get_validate_code),
):
    return ValidateResponse.from_result(use_case.execute(user_id=user.id, code=code, amount=amount))


@router.post("/{code}/redeem", response_model=RedeemResponse, summary="Активировать код")
def redeem_code(
    code: str,
    body: RedeemRequest,
    user: User = Depends(get_current_user),
    use_case: RedeemCode = Depends(get_redeem_code),
):
    result = use_case.execute(user_id=user.id, code=code, order_id=body.order_id, amount=body.amount)
    return RedeemResponse.from_result(result)


@router.post("/{promo_code_id}/revoke", response_model=PromoCodeResponse, summary="Отозвать код (админ)")
def revoke_code(
    promo_code_id: int,
    admin: User = Depends(require_admin),
    use_case: RevokeCode = Depends(get_revoke_code),
):
    return PromoCodeResponse.from_entity(use_case.execute(owner_id=admin.id, promo_code_id=promo_code_id))



"""Эндпоинты регистрации и входа (слой Adapters)."""
from fastapi import APIRouter, Depends
from fastapi.security import OAuth2PasswordRequestForm

from app.adapters.api.dependencies import (
    get_authenticate_user,
    get_current_user,
    get_jwt_service,
    get_register_user,
)
from app.adapters.api.schemas import RegisterRequest, TokenResponse, UserResponse
from app.adapters.auth.security import JwtService
from app.domain.entities.user import User
from app.use_cases.auth import AuthenticateUser, RegisterUser

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/register", response_model=UserResponse, status_code=201, summary="Регистрация клиента")
def register(body: RegisterRequest, use_case: RegisterUser = Depends(get_register_user)):
    # Роль не принимается из запроса: через API создаются только клиенты
    user = use_case.execute(email=body.email, password=body.password)
    return UserResponse.from_entity(user)


@router.post("/login", response_model=TokenResponse, summary="Вход (получение JWT)")
def login(
    form: OAuth2PasswordRequestForm = Depends(),
    use_case: AuthenticateUser = Depends(get_authenticate_user),
    jwt_service: JwtService = Depends(get_jwt_service),
):
    # Поле username в форме - это email (так устроен стандарт OAuth2 и кнопка Authorize в Swagger)
    user = use_case.execute(email=form.username, password=form.password)
    token = jwt_service.create_access_token(user_id=user.id, role=user.role.value)
    return TokenResponse(access_token=token)


@router.get("/me", response_model=UserResponse, summary="Текущий пользователь")
def me(user: User = Depends(get_current_user)):
    return UserResponse.from_entity(user)



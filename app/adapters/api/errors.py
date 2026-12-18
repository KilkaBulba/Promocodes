"""Единый формат ошибок API: {"code": "...", "message": "..."} (слой Adapters)."""
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.domain import exceptions as ex

STATUS_BY_ERROR: dict[type[ex.DomainError], int] = {
    ex.InvalidParameters: 422,
    ex.MinOrderAmountNotMet: 422,
    ex.InvalidCredentials: 401,
    ex.CampaignAccessDenied: 403,
    ex.CodeNotFound: 404,
    ex.CampaignNotFound: 404,
    ex.CodeExpired: 410,
    ex.CodeRevoked: 410,
    ex.CodeNotYetValid: 409,
    ex.CodeAlreadyExists: 409,
    ex.CodeAlreadyRevoked: 409,
    ex.UsageLimitExceeded: 409,
    ex.UserLimitExceeded: 409,
    ex.OrderAlreadyRedeemed: 409,
    ex.EmailAlreadyExists: 409,
}

HTTP_CODE_NAMES = {
    400: "bad_request",
    401: "unauthorized",
    403: "forbidden",
    404: "not_found",
    405: "method_not_allowed",
}


def status_for(error: ex.DomainError) -> int:
    for cls in type(error).__mro__:
        if cls in STATUS_BY_ERROR:
            return STATUS_BY_ERROR[cls]
    return 400


def _error_response(status_code: int, code: str, message: str, headers: dict | None = None, **extra) -> JSONResponse:
    headers = dict(headers or {})
    if status_code == 401:
        headers.setdefault("WWW-Authenticate", "Bearer")
    return JSONResponse(
        status_code=status_code,
        content={"code": code, "message": message, **extra},
        headers=headers,
    )


def register_error_handlers(app: FastAPI) -> None:
    @app.exception_handler(ex.DomainError)
    async def handle_domain_error(request: Request, exc: ex.DomainError) -> JSONResponse:
        return _error_response(status_for(exc), exc.code, exc.message)

    @app.exception_handler(StarletteHTTPException)
    async def handle_http_exception(request: Request, exc: StarletteHTTPException) -> JSONResponse:
        code = HTTP_CODE_NAMES.get(exc.status_code, "http_error")
        return _error_response(exc.status_code, code, str(exc.detail), headers=exc.headers)

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(request: Request, exc: RequestValidationError) -> JSONResponse:
        details = [
            {"field": ".".join(str(part) for part in err["loc"]), "message": err["msg"]}
            for err in exc.errors()
        ]
        return _error_response(422, "validation_error", "Ошибка валидации запроса", details=details)



"""Иерархия бизнес-ошибок (слой Domain).

Исключения ничего не знают про HTTP. Маппинг в коды ответов делает
app/adapters/api/errors.py. Поле `code` - машинное имя ошибки для JSON-ответа.
"""
from __future__ import annotations


class DomainError(Exception):
    """Базовая бизнес-ошибка."""

    code = "domain_error"
    default_message = "Ошибка бизнес-логики"

    def __init__(self, message: str | None = None) -> None:
        self.message = message or self.default_message
        super().__init__(self.message)


# --- Валидация параметров ---
class InvalidParameters(DomainError):
    code = "invalid_parameters"
    default_message = "Некорректные параметры"


# --- Промокоды ---
class CodeNotFound(DomainError):
    code = "code_not_found"
    default_message = "Промокод не найден"


class CodeAlreadyExists(DomainError):
    code = "code_already_exists"
    default_message = "Промокод с таким значением уже существует"


class CodeNotYetValid(DomainError):
    code = "code_not_yet_valid"
    default_message = "Срок действия промокода ещё не наступил"


class CodeExpired(DomainError):
    code = "code_expired"
    default_message = "Срок действия промокода истёк"


class CodeRevoked(DomainError):
    code = "code_revoked"
    default_message = "Промокод отозван"


class CodeAlreadyRevoked(DomainError):
    code = "code_already_revoked"
    default_message = "Промокод уже отозван"


class UsageLimitExceeded(DomainError):
    code = "usage_limit_exceeded"
    default_message = "Лимит активаций промокода исчерпан"


class UserLimitExceeded(DomainError):
    code = "user_limit_exceeded"
    default_message = "Вы уже использовали этот промокод максимальное число раз"


class MinOrderAmountNotMet(DomainError):
    code = "min_order_amount_not_met"
    default_message = "Сумма заказа меньше минимальной для этого промокода"


class OrderAlreadyRedeemed(DomainError):
    code = "order_already_redeemed"
    default_message = "К этому заказу промокод уже применён"


# --- Кампании ---
class CampaignNotFound(DomainError):
    code = "campaign_not_found"
    default_message = "Кампания не найдена"


class CampaignAccessDenied(DomainError):
    code = "campaign_access_denied"
    default_message = "Нет доступа к этой кампании"


# --- Пользователи и аутентификация ---
class EmailAlreadyExists(DomainError):
    code = "email_already_exists"
    default_message = "Пользователь с таким email уже зарегистрирован"


class InvalidCredentials(DomainError):
    code = "invalid_credentials"
    default_message = "Неверный email или пароль"



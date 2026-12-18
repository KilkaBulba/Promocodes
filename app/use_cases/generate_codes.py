"""Пакетная генерация промокодов (слой Use Cases)."""
from __future__ import annotations

import re
import secrets
from collections.abc import Callable

from app.domain.entities.promo_code import PromoCode
from app.domain.exceptions import CodeAlreadyExists, InvalidParameters
from app.domain.repositories import CampaignRepository, PromoCodeRepository
from app.use_cases.queries import get_owned_campaign

# Без похожих символов: 0/O и 1/I
ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
DEFAULT_LENGTH = 8
MIN_LENGTH, MAX_LENGTH = 6, 32
MAX_COUNT = 1000
MAX_ATTEMPTS = 10
_PREFIX_RE = re.compile(r"^[A-Z0-9-]{0,16}$")


def random_code_part(length: int) -> str:
    return "".join(secrets.choice(ALPHABET) for _ in range(length))


class GenerateCodes:
    def __init__(
        self,
        campaigns: CampaignRepository,
        promo_codes: PromoCodeRepository,
        random_part: Callable[[int], str] = random_code_part,
    ) -> None:
        self._campaigns = campaigns
        self._promo_codes = promo_codes
        self._random_part = random_part  # подменяется в тестах

    def execute(
        self,
        owner_id: int,
        campaign_id: int,
        count: int,
        length: int = DEFAULT_LENGTH,
        prefix: str | None = None,
    ) -> list[PromoCode]:
        if not (1 <= count <= MAX_COUNT):
            raise InvalidParameters(f"Количество кодов должно быть от 1 до {MAX_COUNT}")
        if not (MIN_LENGTH <= length <= MAX_LENGTH):
            raise InvalidParameters(f"Длина кода должна быть от {MIN_LENGTH} до {MAX_LENGTH}")
        prefix = (prefix or "").strip().upper()
        if not _PREFIX_RE.match(prefix):
            raise InvalidParameters("Префикс: до 16 символов, только A-Z, 0-9 и дефис")
        head = f"{prefix}-" if prefix and not prefix.endswith("-") else prefix

        campaign = get_owned_campaign(self._campaigns, campaign_id, owner_id)

        accepted: dict[str, None] = {}  # dict сохраняет порядок
        for _ in range(MAX_ATTEMPTS):
            candidates = {head + self._random_part(length) for _ in range(count - len(accepted))}
            taken = self._promo_codes.get_existing_codes(list(candidates))
            for candidate in candidates - taken:
                accepted[candidate] = None
            if len(accepted) >= count:
                break
        else:
            raise CodeAlreadyExists("Не удалось подобрать уникальные коды - увеличьте длину кода")

        entities = [campaign.issue_code(code) for code in list(accepted)[:count]]
        return self._promo_codes.add_many(entities)



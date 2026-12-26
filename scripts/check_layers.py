"""Проверка правила зависимостей Чистой архитектуры по импортам.

Слои (от внутреннего к внешнему): domain -> use_cases -> adapters -> infrastructure.
Правило: модуль может импортировать только свой слой и более внутренние.
Дополнительно: domain и use_cases не должны импортировать внешние библиотеки
(fastapi, sqlalchemy, pydantic, jwt, bcrypt, starlette).

Запуск из корня проекта:  python scripts/check_layers.py
Код возврата 0 - нарушений нет, 1 - есть нарушения (удобно для CI).
"""
from __future__ import annotations

import ast
import sys
from pathlib import Path

LAYERS = {"domain": 0, "use_cases": 1, "adapters": 2, "infrastructure": 3}
FORBIDDEN_IN_CORE = {"fastapi", "sqlalchemy", "pydantic", "jwt", "bcrypt", "starlette"}
CORE_LAYERS = ("domain", "use_cases")


def imported_modules(path: Path) -> list[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    modules: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom) and node.module:
            modules.append(node.module)
        elif isinstance(node, ast.Import):
            modules.extend(alias.name for alias in node.names)
    return modules


def check(root: Path) -> list[str]:
    problems: list[str] = []
    for path in sorted((root / "app").rglob("*.py")):
        parts = path.relative_to(root).parts  # ('app', '<слой>', ...)
        own_layer = parts[1] if len(parts) > 2 else None
        if own_layer not in LAYERS:
            continue
        for module in imported_modules(path):
            top = module.split(".")
            if top[0] == "app" and len(top) > 1 and top[1] in LAYERS:
                if LAYERS[top[1]] > LAYERS[own_layer]:
                    problems.append(f"{path}: слой {own_layer} импортирует внешний слой {top[1]} ({module})")
            if own_layer in CORE_LAYERS and top[0] in FORBIDDEN_IN_CORE:
                problems.append(f"{path}: слой {own_layer} импортирует библиотеку {top[0]}")
    return problems


def main() -> int:
    root = Path(__file__).resolve().parent.parent
    problems = check(root)
    for line in problems:
        print("НАРУШЕНИЕ:", line)
    checked = len(list((root / "app").rglob("*.py")))
    print(f"Проверено файлов: {checked}. Нарушений: {len(problems)}")
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())

"""Общие данные тестов: примеры ответов берутся из описания API в корне репозитория."""

from __future__ import annotations

import copy
import json
from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

SPEC_PATH = Path(__file__).resolve().parents[3] / "openapi" / "qaida-public-v1.json"


@pytest.fixture(scope="session")
def spec() -> dict[str, Any]:
    if not SPEC_PATH.exists():
        pytest.skip("openapi/qaida-public-v1.json is not next to the package (sdist tested alone)")
    return json.loads(SPEC_PATH.read_text(encoding="utf-8"))  # type: ignore[no-any-return]


@pytest.fixture
def example(spec: dict[str, Any]) -> Callable[[str], dict[str, Any]]:
    """Пример ответа 200 ручки GET из описания; копия, ее можно менять."""

    def get(path: str) -> dict[str, Any]:
        content = spec["paths"][path]["get"]["responses"]["200"]["content"]["application/json"]
        return copy.deepcopy(content["example"])  # type: ignore[no-any-return]

    return get

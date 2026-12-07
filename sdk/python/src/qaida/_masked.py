"""Поле, закрытое по дополнительному доступу (п. 3.6 Условий): в ответе API строка "*****"."""

from __future__ import annotations

from typing import Any, Final, TypeVar

MASK: Final = "*****"

T = TypeVar("T")


class Masked:
    """Value hidden by the API: the account has no extra-fields access (Terms of use, 3.6).

    Falsy, so ``if house.floors:`` skips it, but distinct from ``None`` ("no data").
    """

    __slots__ = ()
    _instance: Masked | None = None

    def __new__(cls) -> Masked:
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __bool__(self) -> bool:
        return False

    def __repr__(self) -> str:
        return "MASKED"

    def __str__(self) -> str:
        return MASK

    def __reduce__(self) -> str:
        return "MASKED"


MASKED: Final = Masked()


def unmask(value: Any) -> Any:
    """'*****' → MASKED, anything else unchanged."""
    return MASKED if value == MASK else value

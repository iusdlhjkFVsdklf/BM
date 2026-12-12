"""Block type → Python function."""
from __future__ import annotations

from typing import Any, Callable

STATEMENTS: dict[str, Callable[[Any, dict], None]] = {}
VALUES: dict[str, Callable[[Any, dict], Any]] = {}


def statement(type_name: str):
    def deco(fn):
        STATEMENTS[type_name] = fn
        return fn
    return deco


def value(type_name: str):
    def deco(fn):
        VALUES[type_name] = fn
        return fn
    return deco

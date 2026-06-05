from __future__ import annotations

from typing import Any


def display_text(value: Any) -> str:
    return str(value or "").replace("完成度", "自我评价")


def display_list(values: list[Any]) -> list[str]:
    return [display_text(value) for value in values]


def display_data(value: Any) -> Any:
    if isinstance(value, dict):
        return {key: display_data(item) for key, item in value.items()}
    if isinstance(value, list):
        return [display_data(item) for item in value]
    if isinstance(value, str):
        return display_text(value)
    return value

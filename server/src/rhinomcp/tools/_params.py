"""Private helpers for building command params (not a tool module: the leading
underscore keeps it out of tool auto-discovery)."""

import math
from typing import Any, Dict, List


def given(**fields: Any) -> Dict[str, Any]:
    """The fields that were passed, without the ones left at None."""
    return {name: value for name, value in fields.items() if value is not None}


def _is_number(value: Any) -> bool:
    return (
        isinstance(value, (int, float))
        and not isinstance(value, bool)
        and math.isfinite(value)
    )


def vector3(tool: str, name: str, value: Any, nonzero: bool = False) -> List[float]:
    """value as [x, y, z] of finite numbers, or a ValueError naming the tool."""
    if (
        not isinstance(value, (list, tuple))
        or len(value) != 3
        or not all(_is_number(v) for v in value)
    ):
        raise ValueError(f"{tool} {name} must be [x, y, z] with three finite numbers.")
    if nonzero and not any(value):
        raise ValueError(f"{tool} {name} must not be a zero vector.")
    return list(value)


def positive_number(tool: str, name: str, value: Any) -> float:
    """value as a finite number above zero, or a ValueError naming the tool."""
    if not _is_number(value) or value <= 0:
        raise ValueError(f"{tool} {name} must be a number greater than zero.")
    return value


def whole_number(tool: str, name: str, value: Any, low: int, high: int) -> int:
    """value as an integer in [low, high], or a ValueError naming the tool."""
    if (
        isinstance(value, bool)
        or not isinstance(value, int)
        or not low <= value <= high
    ):
        raise ValueError(f"{tool} {name} must be an integer in [{low}, {high}].")
    return value


def object_ids(tool: str, name: str, value: Any) -> List[str]:
    """value as one or more distinct id strings, or a ValueError naming the tool."""
    if (
        not isinstance(value, (list, tuple))
        or not value
        or not all(isinstance(v, str) for v in value)
    ):
        raise ValueError(f"{tool} {name} must list at least one object id.")
    if len(set(value)) != len(value):
        raise ValueError(f"{tool} {name} must not repeat an id.")
    return list(value)

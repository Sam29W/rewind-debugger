"""Safe value serialization for traces.

Converts Python values into JSON-friendly forms without ever calling a user-defined
__repr__. Depth is capped at 3, collections at 50 items, strings at 200 characters,
and self-referencing containers are handled by showing their type name.
"""

from __future__ import annotations

import math
from typing import Any, Dict, Set

MAX_DEPTH = 3
MAX_ITEMS = 50
MAX_STR = 200


def encode(value: Any, depth: int = 0, seen: Set[int] | None = None) -> Any:
    """Encode *value* into a JSON-safe representation.

    Returns a dict like {"type": "...", "value": ...} for containers so the
    consumer can tell encoded structure from plain scalars.
    """
    if seen is None:
        seen = set()

    # Scalars pass straight through.
    if value is None or isinstance(value, (bool, int, float, str)):
        return _scalar(value)

    # Functions, modules, classes, instances: never call user __repr__.
    if isinstance(value, type):
        return {"type": "class", "name": value.__name__}
    if callable(value):
        return {"type": "function", "name": getattr(value, "__name__", type(value).__name__)}
    return _object(value, depth, seen)


def _scalar(value: Any) -> Any:
    if isinstance(value, str):
        return value if len(value) <= MAX_STR else value[:MAX_STR] + "..."
    if isinstance(value, float):
        if math.isnan(value):
            return "NaN"
        if math.isinf(value):
            return "Infinity" if value > 0 else "-Infinity"
    return value


def _object(value: Any, depth: int, seen: Set[int]) -> Any:
    marker = id(value)
    if marker in seen:
        return {"type": type(value).__name__, "name": "circular"}
    seen.add(marker)
    try:
        if depth >= MAX_DEPTH:
            return {"type": type(value).__name__, "name": "max_depth"}
        if isinstance(value, (list, tuple)):
            return _sequence(value, depth, seen)
        if isinstance(value, dict):
            return _mapping(value, depth, seen)
        if isinstance(value, set):
            return _set(value, depth, seen)
        return _generic_object(value, depth, seen)
    finally:
        seen.discard(marker)


def _sequence(value: Any, depth: int, seen: Set[int]) -> Any:
    kind = "list" if isinstance(value, list) else "tuple"
    items = [encode(v, depth + 1, seen) for v in value[:MAX_ITEMS]]
    truncated = len(value) > MAX_ITEMS
    result: Dict[str, Any] = {"type": kind, "items": items}
    if truncated:
        result["truncated"] = True
    return result


def _set(value: Any, depth: int, seen: Set[int]) -> Any:
    items = [encode(v, depth + 1, seen) for v in list(value)[:MAX_ITEMS]]
    truncated = len(value) > MAX_ITEMS
    result: Dict[str, Any] = {"type": "set", "items": items}
    if truncated:
        result["truncated"] = True
    return result


def _mapping(value: Any, depth: int, seen: Set[int]) -> Any:
    items: Dict[str, Any] = {}
    for key, val in list(value.items())[:MAX_ITEMS]:
        items[str(key)] = encode(val, depth + 1, seen)
    result: Dict[str, Any] = {"type": "dict", "items": items}
    if len(value) > MAX_ITEMS:
        result["truncated"] = True
    return result


def _generic_object(value: Any, depth: int, seen: Set[int]) -> Any:
    attrs: Dict[str, Any] = {}
    try:
        for name in dir(value):
            if name.startswith("__"):
                continue
            try:
                attr = getattr(value, name)
            except Exception:
                continue
            if callable(attr):
                continue
            attrs[name] = encode(attr, depth + 1, seen)
    except Exception:
        pass
    return {"type": type(value).__name__, "attrs": attrs}

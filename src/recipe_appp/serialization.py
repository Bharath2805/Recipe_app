from __future__ import annotations

import json
import re
from typing import Any

JsonValue = dict[str, Any] | list[Any]


def _reject_nonstandard_constant(value: str) -> None:
    raise ValueError(f"unsupported JSON numeric constant {value!r}")


def _reject_duplicate_object_keys(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON object key {key!r}")
        result[key] = value
    return result


def strict_json_loads(text: str) -> Any:
    """Load standards-compliant JSON while rejecting duplicate object keys."""
    return json.loads(
        text,
        parse_constant=_reject_nonstandard_constant,
        object_pairs_hook=_reject_duplicate_object_keys,
    )


def extract_json_value(value: Any) -> JsonValue | None:
    """Extract the first complete JSON object or array without mutating its text."""
    if isinstance(value, (dict, list)):
        return value
    if not isinstance(value, str) or not value.strip():
        return None

    text = value.strip()
    candidates = [text]
    fenced = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", text, flags=re.DOTALL | re.IGNORECASE)
    if fenced:
        candidates.insert(0, fenced.group(1).strip())

    for candidate in candidates:
        try:
            parsed = json.loads(candidate)
        except json.JSONDecodeError:
            continue
        if isinstance(parsed, (dict, list)):
            return parsed

    decoder = json.JSONDecoder()
    for index, character in enumerate(text):
        if character not in "{[":
            continue
        try:
            parsed, _ = decoder.raw_decode(text[index:])
        except json.JSONDecodeError:
            continue
        if isinstance(parsed, (dict, list)):
            return parsed

    return None


def extract_recipe_object(value: Any, *, max_depth: int = 4) -> dict[str, Any] | None:
    """Extract a legacy/current recipe object from bounded result wrappers."""
    if max_depth < 1:
        raise ValueError("max_depth must be positive")
    current = value
    for _ in range(max_depth):
        parsed = extract_json_value(current)
        if not isinstance(parsed, dict):
            return None
        if any(
            key in parsed
            for key in ("title", "ingredients", "preparationDesc", "nutrients", "basicInformation")
        ):
            return parsed
        if "result" not in parsed:
            return None
        current = parsed["result"]
    return None

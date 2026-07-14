from __future__ import annotations

import json
import math
import re
from copy import deepcopy
from typing import Any


class ExternalResponseError(ValueError):
    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code


def _reject_constant(value: str) -> None:
    raise ExternalResponseError(
        "non_finite_number",
        f"External JSON contains unsupported numeric constant {value!r}.",
    )


def _unique_object(pairs: list[tuple[str, Any]]) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key, value in pairs:
        if key in result:
            raise ExternalResponseError(
                "duplicate_key",
                f"External JSON contains duplicate object key {key!r}.",
            )
        result[key] = value
    return result


def _validate_tree(value: Any, *, max_depth: int, max_nodes: int) -> None:
    pending: list[tuple[Any, int]] = [(value, 1)]
    nodes = 0
    while pending:
        current, depth = pending.pop()
        nodes += 1
        if nodes > max_nodes:
            raise ExternalResponseError(
                "response_too_complex",
                "External JSON exceeds the supported structural complexity.",
            )
        if depth > max_depth:
            raise ExternalResponseError(
                "response_too_deep",
                "External JSON exceeds the supported nesting depth.",
            )
        if isinstance(current, dict):
            pending.extend((item, depth + 1) for item in current.values())
        elif isinstance(current, list):
            pending.extend((item, depth + 1) for item in current)
        elif isinstance(current, float) and not math.isfinite(current):
            raise ExternalResponseError(
                "non_finite_number",
                "External JSON contains a non-finite number.",
            )


def parse_external_json_object(
    value: Any,
    *,
    max_chars: int = 200_000,
    max_depth: int = 30,
    max_nodes: int = 20_000,
    transformation_log: list[str] | None = None,
) -> dict[str, Any]:
    """Parse exactly one model-produced JSON object, optionally in one JSON fence."""
    if isinstance(value, dict):
        parsed: Any = deepcopy(value)
    elif isinstance(value, str):
        text = value.strip()
        if not text:
            raise ExternalResponseError("empty_response", "External response is empty.")
        if len(text) > max_chars:
            raise ExternalResponseError(
                "response_too_large",
                "External response exceeds the supported size limit.",
            )
        fenced = re.fullmatch(
            r"```(?:json)?\s*\n?(.*?)\n?\s*```",
            text,
            flags=re.DOTALL | re.IGNORECASE,
        )
        candidate = fenced.group(1).strip() if fenced else text
        if fenced and transformation_log is not None:
            transformation_log.append("removed one complete Markdown JSON fence")
        try:
            parsed = json.loads(
                candidate,
                parse_constant=_reject_constant,
                object_pairs_hook=_unique_object,
            )
        except ExternalResponseError:
            raise
        except (json.JSONDecodeError, RecursionError) as exc:
            raise ExternalResponseError(
                "invalid_json",
                "External response must contain exactly one complete JSON object.",
            ) from exc
    else:
        raise ExternalResponseError(
            "wrong_response_type",
            "External response must be a JSON object or JSON text.",
        )

    if not isinstance(parsed, dict):
        raise ExternalResponseError(
            "wrong_response_type",
            "External response JSON must be an object.",
        )
    _validate_tree(parsed, max_depth=max_depth, max_nodes=max_nodes)
    return parsed

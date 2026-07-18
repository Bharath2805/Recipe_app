"""Local phase-timing hooks for recipe runs.

This module does not receive provider-reported token usage or billing data.
The hooks only record local phase timing; the per-recipe reporting layer was
removed because nothing consumed it.
"""

from __future__ import annotations

import time
from contextvars import ContextVar
from typing import Any


class TokenTracker:
    def __init__(self) -> None:
        self.phase_start_time: float | None = None

    def start_phase(self, phase_name: str) -> float:
        del phase_name
        self.phase_start_time = time.time()
        return self.phase_start_time

    def log_phase(self, phase: str, input_data: Any, output_data: Any = None) -> None:
        del phase, input_data, output_data
        self.phase_start_time = None


_tracker_context: ContextVar[TokenTracker | None] = ContextVar(
    "recipe_token_tracker",
    default=None,
)


def _current_tracker() -> TokenTracker:
    tracker = _tracker_context.get()
    if tracker is None:
        tracker = TokenTracker()
        _tracker_context.set(tracker)
    return tracker


def start_phase_tracking(phase_name: str) -> float:
    return _current_tracker().start_phase(phase_name)


def log_phase_complete(phase: str, input_data: Any, output_data: Any = None) -> None:
    _current_tracker().log_phase(phase, input_data, output_data)

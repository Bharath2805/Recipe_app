"""Local timing and rough text-size telemetry for recipe runs.

This module does not receive provider-reported token usage or billing data.
Counts are explicitly approximate and must not be used as cost estimates.
"""

from __future__ import annotations

import time
from contextvars import ContextVar
from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Any


@dataclass
class TokenUsage:
    phase: str
    approximate_input_tokens: int
    approximate_output_tokens: int
    approximate_total_tokens: int
    duration_seconds: float
    timestamp: str
    data_size_chars: int


@dataclass
class RecipeTokenReport:
    recipe_id: str
    start_time: str
    end_time: str = ""
    total_duration_seconds: float = 0.0
    phases: list[TokenUsage] = field(default_factory=list)
    approximate_input_tokens: int = 0
    approximate_output_tokens: int = 0
    approximate_total_tokens: int = 0
    estimate_method: str = "character_count_divided_by_four"


class TokenTracker:
    def __init__(self) -> None:
        self.current_recipe: RecipeTokenReport | None = None
        self.phase_start_time: float | None = None
        self.recipe_start_time: float | None = None

    @staticmethod
    def estimate_tokens(data: Any) -> int:
        """Return a rough text-size proxy, not provider token accounting."""
        character_count = len(str(data))
        return (character_count + 3) // 4

    def start_recipe(self, recipe_inputs: dict[str, Any]) -> str:
        recipe_id = f"recipe_{int(time.time())}"
        self.recipe_start_time = time.time()
        self.current_recipe = RecipeTokenReport(
            recipe_id=recipe_id,
            start_time=datetime.now(timezone.utc).isoformat(),
        )
        self.log_phase("INITIAL_INPUT", recipe_inputs, None)
        return recipe_id

    def start_phase(self, phase_name: str) -> float:
        del phase_name
        self.phase_start_time = time.time()
        return self.phase_start_time

    def log_phase(
        self,
        phase: str,
        input_data: Any,
        output_data: Any,
        input_tokens: int | None = None,
        output_tokens: int | None = None,
    ) -> None:
        now = time.time()
        input_count = self.estimate_tokens(input_data) if input_tokens is None else input_tokens
        output_count = self.estimate_tokens(output_data) if output_tokens is None else output_tokens
        usage = TokenUsage(
            phase=phase,
            approximate_input_tokens=input_count,
            approximate_output_tokens=output_count,
            approximate_total_tokens=input_count + output_count,
            duration_seconds=now - (self.phase_start_time or now),
            timestamp=datetime.now(timezone.utc).isoformat(),
            data_size_chars=len(str(input_data)) + len(str(output_data or "")),
        )
        if self.current_recipe is not None:
            self.current_recipe.phases.append(usage)
            self.current_recipe.approximate_input_tokens += input_count
            self.current_recipe.approximate_output_tokens += output_count
            self.current_recipe.approximate_total_tokens += input_count + output_count

    def end_recipe(self) -> RecipeTokenReport | None:
        if self.current_recipe is None:
            return None
        self.current_recipe.end_time = datetime.now(timezone.utc).isoformat()
        if self.recipe_start_time is not None:
            self.current_recipe.total_duration_seconds = time.time() - self.recipe_start_time
        report = self.current_recipe
        self.current_recipe = None
        self.phase_start_time = None
        self.recipe_start_time = None
        return report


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


def start_recipe_tracking(inputs: dict[str, Any]) -> str:
    tracker = TokenTracker()
    _tracker_context.set(tracker)
    return tracker.start_recipe(inputs)


def start_phase_tracking(phase_name: str) -> float:
    return _current_tracker().start_phase(phase_name)


def log_phase_complete(phase: str, input_data: Any, output_data: Any = None) -> None:
    _current_tracker().log_phase(phase, input_data, output_data)


def end_recipe_tracking() -> RecipeTokenReport | None:
    tracker = _tracker_context.get()
    if tracker is None:
        return None
    report = tracker.end_recipe()
    _tracker_context.set(None)
    return report


def quick_log(phase: str, data: Any, start_time: float | None = None) -> float:
    del phase, data, start_time
    return time.time()

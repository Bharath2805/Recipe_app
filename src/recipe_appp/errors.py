from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class ExternalServiceFailure:
    component: str
    code: str
    message: str
    retryable: bool

    def to_dict(self) -> dict[str, Any]:
        return {
            "component": self.component,
            "code": self.code,
            "message": self.message,
            "retryable": self.retryable,
        }


def classify_external_exception(
    exc: BaseException,
    *,
    component: str,
) -> ExternalServiceFailure:
    """Map provider exceptions to stable public errors without echoing secrets or paths."""
    exception_name = type(exc).__name__.casefold()
    exception_text = str(exc).casefold()

    if isinstance(exc, TimeoutError) or "timeout" in exception_name or "timed out" in exception_text:
        return ExternalServiceFailure(
            component,
            "timeout",
            f"{component} timed out.",
            True,
        )
    if "ratelimit" in exception_name or "rate limit" in exception_text or "429" in exception_text:
        return ExternalServiceFailure(
            component,
            "rate_limited",
            f"{component} rate limit was reached.",
            True,
        )
    if (
        "authentication" in exception_name
        or "permission" in exception_name
        or "unauthorized" in exception_text
        or "invalid api key" in exception_text
        or "401" in exception_text
        or "403" in exception_text
    ):
        return ExternalServiceFailure(
            component,
            "authentication_failed",
            f"{component} authentication failed.",
            False,
        )
    if "connection" in exception_name or "connection" in exception_text:
        return ExternalServiceFailure(
            component,
            "unavailable",
            f"{component} is unavailable.",
            True,
        )
    return ExternalServiceFailure(
        component,
        "service_error",
        f"{component} failed.",
        False,
    )

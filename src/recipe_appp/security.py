from __future__ import annotations

import html
import ipaddress
import re
from typing import Any
from urllib.parse import urlparse


def escape_html(value: Any) -> str:
    """Escape untrusted text before interpolation into an HTML fragment."""
    return html.escape(str(value) if value is not None else "", quote=True)


def sanitize_external_url(value: Any) -> str:
    """Return a public HTTP(S) URL or an empty string for unsafe input."""
    if not isinstance(value, str):
        return ""

    candidate = value.strip()
    if not candidate or len(candidate) > 2048 or re.search(r"[\x00-\x20\\]", candidate):
        return ""

    if re.search(r"%(?:0[0-9a-f]|1[0-9a-f]|7f|5c)", candidate, flags=re.IGNORECASE):
        return ""
    try:
        parsed = urlparse(candidate)
        hostname_value = parsed.hostname
    except ValueError:
        return ""
    if parsed.scheme.lower() not in {"http", "https"}:
        return ""
    if not hostname_value or parsed.username or parsed.password:
        return ""

    hostname = hostname_value.rstrip(".").lower()
    if (
        hostname == "localhost"
        or hostname.endswith(
            (".localhost", ".local", ".internal", ".home", ".lan", ".localdomain")
        )
        or "%" in hostname
        or hostname.isdecimal()
        or hostname.startswith("0x")
    ):
        return ""
    if (
        hostname in {"example.com", "www.example.com", "nutriwell-kitchen.com", "www.nutriwell-kitchen.com"}
        or hostname.endswith((".example", ".invalid", ".test"))
    ):
        return ""

    try:
        parsed.port
    except ValueError:
        return ""

    try:
        ascii_hostname = hostname.encode("idna").decode("ascii")
    except UnicodeError:
        return ""
    if len(ascii_hostname) > 253 or any(len(label) > 63 for label in ascii_hostname.split(".")):
        return ""

    try:
        address = ipaddress.ip_address(ascii_hostname)
    except ValueError:
        address = None
    if address and not address.is_global:
        return ""
    # Dotted-numeric hosts (octal, hex, or leading-zero octets such as
    # "0177.0.0.1") resolve as IPv4 through inet_aton but are rejected by the
    # strict parser above, so any all-numeric host that did not parse as a
    # global IP address is refused rather than trusted as a hostname.
    labels = ascii_hostname.split(".")
    if address is None and labels and all(
        re.fullmatch(r"0[xX][0-9a-fA-F]*|[0-9]+", label) for label in labels
    ):
        return ""

    return candidate


def sanitize_image_reference(value: Any) -> str:
    """Images may be remote public URLs; arbitrary local paths are never accepted."""
    candidate = sanitize_external_url(value)
    if not candidate or "placeholder" in candidate.lower():
        return ""
    return candidate

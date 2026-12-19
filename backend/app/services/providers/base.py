import json
import re
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Literal

import httpx

from app.core.config import settings

ProviderName = Literal["pypi", "osv", "github"]
ProviderStatus = Literal[
    "success",
    "not_found",
    "rate_limited",
    "timeout",
    "upstream_error",
    "invalid_response",
    "response_too_large",
    "not_applicable",
]

TRANSIENT_HTTP_STATUSES = frozenset({429, 502, 503, 504})
BEARER_TOKEN_RE = re.compile(r"(Bearer\s+)[A-Za-z0-9._\-]+", re.IGNORECASE)


@dataclass(frozen=True)
class ProviderFetchResult:
    """Typed result returned by every provider HTTP call."""

    provider: ProviderName
    success: bool
    status: ProviderStatus
    http_status_code: int | None = None
    raw_json: dict[str, Any] | list[Any] | None = None
    error_message: str | None = None
    fetched_at: datetime = field(default_factory=lambda: datetime.now(UTC))


def sanitize_error_message(message: str, *, max_length: int = 400) -> str:
    """Redact accidental bearer tokens and cap error message length."""
    redacted = BEARER_TOKEN_RE.sub(r"\1[REDACTED]", message.strip())
    if settings.GITHUB_TOKEN:
        redacted = redacted.replace(settings.GITHUB_TOKEN, "[REDACTED]")
    return redacted[:max_length]


def parse_iso_timestamp(value: str | None) -> datetime | None:
    """Parse an ISO-8601 timestamp into a timezone-aware UTC datetime, or None."""
    if not value or not isinstance(value, str):
        return None
    normalized = value.strip()
    if not normalized:
        return None
    if normalized.endswith("Z"):
        normalized = normalized[:-1] + "+00:00"
    try:
        parsed = datetime.fromisoformat(normalized)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        return parsed.replace(tzinfo=UTC)
    return parsed.astimezone(UTC)


def build_http_client(
    *,
    timeout_seconds: float | None = None,
    user_agent: str | None = None,
) -> httpx.Client:
    """Build a bounded, redirect-disabled httpx.Client suitable for provider APIs."""
    timeout = timeout_seconds if timeout_seconds is not None else settings.HTTP_TIMEOUT_SECONDS
    return httpx.Client(
        timeout=httpx.Timeout(timeout),
        follow_redirects=False,
        headers={
            "User-Agent": user_agent or settings.HTTP_USER_AGENT,
            "Accept": "application/json",
        },
    )


def _read_bounded_body(response: httpx.Response, max_bytes: int) -> tuple[bytes | None, bool]:
    """Stream response body enforcing max_bytes; returns (body_bytes, exceeded)."""
    content_length = response.headers.get("content-length")
    if content_length is not None:
        try:
            if int(content_length) > max_bytes:
                return None, True
        except ValueError:
            pass

    chunks: list[bytes] = []
    total = 0
    for chunk in response.iter_bytes():
        total += len(chunk)
        if total > max_bytes:
            return None, True
        chunks.append(chunk)
    return b"".join(chunks), False


def _classify_http_failure(provider: ProviderName, response: httpx.Response) -> ProviderStatus:
    code = response.status_code
    if code == 404:
        return "not_found"
    if code == 429:
        return "rate_limited"
    if (
        provider == "github"
        and code == 403
        and response.headers.get("x-ratelimit-remaining") == "0"
    ):
        return "rate_limited"
    if 300 <= code < 400:
        # Redirects are intentionally disabled to prevent SSRF / untrusted host hopping.
        return "invalid_response"
    return "upstream_error"


def request_json_with_retries(
    client: httpx.Client,
    *,
    provider: ProviderName,
    method: str,
    url: str,
    headers: dict[str, str] | None = None,
    json_body: dict[str, Any] | None = None,
    max_retries: int | None = None,
    backoff_seconds: float | None = None,
    max_response_bytes: int | None = None,
) -> ProviderFetchResult:
    """Execute a bounded JSON HTTP request with safe retries and error classification."""
    retries = max_retries if max_retries is not None else settings.HTTP_MAX_RETRIES
    backoff = backoff_seconds if backoff_seconds is not None else settings.HTTP_RETRY_BACKOFF_SECONDS
    max_bytes = (
        max_response_bytes if max_response_bytes is not None else settings.HTTP_MAX_RESPONSE_BYTES
    )

    last_result: ProviderFetchResult | None = None

    for attempt in range(retries + 1):
        try:
            with client.stream(method, url, headers=headers, json=json_body) as response:
                status_code = response.status_code

                if status_code != 200:
                    failure_status = _classify_http_failure(provider, response)
                    last_result = ProviderFetchResult(
                        provider=provider,
                        success=False,
                        status=failure_status,
                        http_status_code=status_code,
                        error_message=sanitize_error_message(
                            f"{provider} returned HTTP {status_code} ({failure_status})."
                        ),
                    )
                    if status_code in TRANSIENT_HTTP_STATUSES and attempt < retries:
                        if backoff > 0:
                            time.sleep(backoff * (2**attempt))
                        continue
                    return last_result

                body, exceeded = _read_bounded_body(response, max_bytes)
                if exceeded or body is None:
                    return ProviderFetchResult(
                        provider=provider,
                        success=False,
                        status="response_too_large",
                        http_status_code=status_code,
                        error_message=sanitize_error_message(
                            f"{provider} response exceeded maximum allowed size of {max_bytes} bytes."
                        ),
                    )

                try:
                    parsed = json.loads(body)
                except (ValueError, UnicodeDecodeError):
                    return ProviderFetchResult(
                        provider=provider,
                        success=False,
                        status="invalid_response",
                        http_status_code=status_code,
                        error_message=f"{provider} returned invalid JSON.",
                    )

                if not isinstance(parsed, (dict, list)):
                    return ProviderFetchResult(
                        provider=provider,
                        success=False,
                        status="invalid_response",
                        http_status_code=status_code,
                        error_message=f"{provider} returned unexpected JSON root type.",
                    )

                return ProviderFetchResult(
                    provider=provider,
                    success=True,
                    status="success",
                    http_status_code=status_code,
                    raw_json=parsed,
                )

        except httpx.TimeoutException:
            last_result = ProviderFetchResult(
                provider=provider,
                success=False,
                status="timeout",
                error_message=f"{provider} request timed out.",
            )
        except httpx.RequestError:
            last_result = ProviderFetchResult(
                provider=provider,
                success=False,
                status="upstream_error",
                error_message=f"{provider} connection failed.",
            )

        if attempt < retries and backoff > 0:
            time.sleep(backoff * (2**attempt))

    return last_result or ProviderFetchResult(
        provider=provider,
        success=False,
        status="upstream_error",
        error_message=f"{provider} request failed.",
    )

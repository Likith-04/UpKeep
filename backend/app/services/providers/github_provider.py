import re
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from urllib.parse import quote, urlsplit

import httpx

from app.services.providers.base import (
    ProviderFetchResult,
    parse_iso_timestamp,
    request_json_with_retries,
)

GITHUB_SEGMENT_RE = re.compile(r"^[A-Za-z0-9_.-]+$")
RESERVED_GITHUB_OWNERS = frozenset(
    {
        "about",
        "apps",
        "collections",
        "enterprise",
        "events",
        "explore",
        "features",
        "issues",
        "login",
        "marketplace",
        "notifications",
        "orgs",
        "pricing",
        "pulls",
        "search",
        "settings",
        "signup",
        "sponsors",
        "topics",
        "users",
    }
)
ALLOWED_GITHUB_HOSTS = frozenset({"github.com", "www.github.com"})


@dataclass(frozen=True)
class NormalizedRepositoryHealth:
    """Normalized upstream GitHub repository activity metrics."""

    repository_url: str
    stars: int | None
    forks: int | None
    open_issues: int | None
    last_pushed_at: datetime | None
    archived: bool | None


def parse_github_owner_repo(raw_url: str | None) -> tuple[str, str] | None:
    """Strictly extract (owner, repo) from a trusted GitHub repository URL.

    Returns None for non-GitHub hosts, userinfo tricks, custom ports, path traversal,
    reserved GitHub routes, or malformed URLs.
    """
    if not raw_url or not isinstance(raw_url, str):
        return None
    candidate = raw_url.strip()
    if not candidate:
        return None

    try:
        parsed = urlsplit(candidate)
    except ValueError:
        return None

    if parsed.scheme.lower() not in {"http", "https"}:
        return None
    if parsed.username is not None or parsed.password is not None:
        return None
    if parsed.port is not None:
        return None
    if (parsed.hostname or "").lower() not in ALLOWED_GITHUB_HOSTS:
        return None

    segments = [seg for seg in parsed.path.split("/") if seg]
    if len(segments) < 2:
        return None

    owner = segments[0]
    repo = segments[1]
    if repo.lower().endswith(".git"):
        repo = repo[:-4]

    if not owner or not repo:
        return None
    if owner in {".", ".."} or repo in {".", ".."}:
        return None
    if owner.lower() in RESERVED_GITHUB_OWNERS:
        return None
    if not GITHUB_SEGMENT_RE.match(owner) or not GITHUB_SEGMENT_RE.match(repo):
        return None

    return owner, repo


def _non_negative_int(value: Any) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int):
        return None
    return value if value >= 0 else None


def normalize_github_response(
    raw_json: dict[str, Any],
    *,
    fallback_url: str,
) -> NormalizedRepositoryHealth:
    """Extract normalized GitHub repository metrics from /repos/{owner}/{repo} JSON."""
    html_url = raw_json.get("html_url")
    repo_url = html_url.strip() if isinstance(html_url, str) and html_url.strip() else fallback_url
    archived_val = raw_json.get("archived")
    archived = archived_val if isinstance(archived_val, bool) else None

    return NormalizedRepositoryHealth(
        repository_url=repo_url,
        stars=_non_negative_int(raw_json.get("stargazers_count")),
        forks=_non_negative_int(raw_json.get("forks_count")),
        open_issues=_non_negative_int(raw_json.get("open_issues_count")),
        last_pushed_at=parse_iso_timestamp(raw_json.get("pushed_at")),
        archived=archived,
    )


def fetch_github_repository(
    client: httpx.Client,
    repo_url: str | None,
    *,
    github_token: str | None = None,
) -> tuple[ProviderFetchResult, NormalizedRepositoryHealth | None]:
    """Fetch GitHub repo metadata strictly via the fixed api.github.com host."""
    parsed = parse_github_owner_repo(repo_url)
    if parsed is None:
        return (
            ProviderFetchResult(
                provider="github",
                success=False,
                status="not_applicable",
                error_message="No valid GitHub repository URL available for this package.",
            ),
            None,
        )

    owner, repo = parsed
    canonical_repo_url = f"https://github.com/{owner}/{repo}"
    api_url = f"https://api.github.com/repos/{quote(owner, safe='')}/{quote(repo, safe='')}"

    headers = {"Accept": "application/vnd.github+json"}
    if github_token and github_token.strip():
        headers["Authorization"] = f"Bearer {github_token.strip()}"

    result = request_json_with_retries(
        client,
        provider="github",
        method="GET",
        url=api_url,
        headers=headers,
    )
    if not result.success:
        return result, None

    if not isinstance(result.raw_json, dict):
        return (
            ProviderFetchResult(
                provider="github",
                success=False,
                status="invalid_response",
                http_status_code=result.http_status_code,
                error_message="github returned an unexpected JSON structure.",
            ),
            None,
        )

    normalized = normalize_github_response(result.raw_json, fallback_url=canonical_repo_url)
    return result, normalized

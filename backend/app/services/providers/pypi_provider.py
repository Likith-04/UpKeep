from dataclasses import dataclass
from datetime import datetime
from typing import Any
from urllib.parse import quote

import httpx

from app.services.providers.base import (
    ProviderFetchResult,
    parse_iso_timestamp,
    request_json_with_retries,
)
from app.services.providers.github_provider import parse_github_owner_repo

PREFERRED_REPO_URL_KEYS = (
    "source",
    "source code",
    "repository",
    "code",
    "github",
    "homepage",
    "home",
)


@dataclass(frozen=True)
class NormalizedPyPIMetadata:
    """Normalized package metadata extracted from PyPI JSON API."""

    latest_version: str | None
    description: str | None
    source_repository_url: str | None
    latest_release_date: datetime | None


def _extract_github_repository_url(info: dict[str, Any]) -> str | None:
    """Discover a trustworthy GitHub repository URL from PyPI info metadata."""
    project_urls = info.get("project_urls")
    candidates: list[str] = []

    if isinstance(project_urls, dict):
        lowered = {
            str(k).strip().lower(): v
            for k, v in project_urls.items()
            if isinstance(v, str) and v.strip()
        }
        for key in PREFERRED_REPO_URL_KEYS:
            if key in lowered:
                candidates.append(lowered[key].strip())
        # Fallback: inspect remaining project_urls values in order
        for val in lowered.values():
            if val.strip() not in candidates:
                candidates.append(val.strip())

    home_page = info.get("home_page")
    if isinstance(home_page, str) and home_page.strip():
        candidates.append(home_page.strip())

    for candidate in candidates:
        parsed = parse_github_owner_repo(candidate)
        if parsed is not None:
            owner, repo = parsed
            return f"https://github.com/{owner}/{repo}"

    return None


def _extract_latest_release_date(
    raw_json: dict[str, Any],
    latest_version: str | None,
) -> datetime | None:
    if not latest_version:
        return None
    releases = raw_json.get("releases")
    if not isinstance(releases, dict):
        return None
    files = releases.get(latest_version)
    if not isinstance(files, list):
        return None

    timestamps: list[datetime] = []
    for entry in files:
        if not isinstance(entry, dict):
            continue
        ts = parse_iso_timestamp(entry.get("upload_time_iso_8601") or entry.get("upload_time"))
        if ts is not None:
            timestamps.append(ts)

    return max(timestamps) if timestamps else None


def normalize_pypi_response(raw_json: dict[str, Any]) -> NormalizedPyPIMetadata | None:
    """Extract normalized PyPI metadata, returning None if required 'info' object is missing."""
    info = raw_json.get("info")
    if not isinstance(info, dict):
        return None

    raw_version = info.get("version")
    latest_version = (
        raw_version.strip() if isinstance(raw_version, str) and raw_version.strip() else None
    )
    raw_summary = info.get("summary")
    description = (
        raw_summary.strip() if isinstance(raw_summary, str) and raw_summary.strip() else None
    )

    return NormalizedPyPIMetadata(
        latest_version=latest_version,
        description=description,
        source_repository_url=_extract_github_repository_url(info),
        latest_release_date=_extract_latest_release_date(raw_json, latest_version),
    )


def fetch_pypi_package(
    client: httpx.Client,
    canonical_package_name: str,
) -> tuple[ProviderFetchResult, NormalizedPyPIMetadata | None]:
    """Fetch package metadata from the official PyPI JSON API."""
    url = f"https://pypi.org/pypi/{quote(canonical_package_name, safe='')}/json"
    result = request_json_with_retries(
        client,
        provider="pypi",
        method="GET",
        url=url,
    )
    if not result.success:
        return result, None

    if not isinstance(result.raw_json, dict):
        return (
            ProviderFetchResult(
                provider="pypi",
                success=False,
                status="invalid_response",
                http_status_code=result.http_status_code,
                error_message="pypi returned an unexpected JSON structure.",
            ),
            None,
        )

    normalized = normalize_pypi_response(result.raw_json)
    if normalized is None:
        return (
            ProviderFetchResult(
                provider="pypi",
                success=False,
                status="invalid_response",
                http_status_code=result.http_status_code,
                error_message="pypi response missing required 'info' object.",
            ),
            None,
        )

    return result, normalized

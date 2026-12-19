from dataclasses import dataclass
from typing import Any

import httpx

from app.services.providers.base import ProviderFetchResult, request_json_with_retries

OSV_QUERY_URL = "https://api.osv.dev/v1/query"
MAX_OSV_PAGES = 5


@dataclass(frozen=True)
class NormalizedVulnerability:
    """Normalized advisory extracted from OSV.dev without inventing severity."""

    advisory_id: str
    summary: str | None
    severity: str | None
    affected_ranges: list[dict[str, Any]]
    references: list[dict[str, Any]]


def _extract_severity(entry: dict[str, Any]) -> str | None:
    """Extract explicit string severity from database_specific.severity if provided.

    Never invents CVSS scores or converts unknown entries into severity labels.
    """
    db_specific = entry.get("database_specific")
    if isinstance(db_specific, dict):
        sev = db_specific.get("severity")
        if isinstance(sev, str) and sev.strip():
            return sev.strip().upper()[:32]
    return None


def _extract_affected_ranges(entry: dict[str, Any]) -> list[dict[str, Any]]:
    affected = entry.get("affected")
    if not isinstance(affected, list):
        return []
    collected: list[dict[str, Any]] = []
    for pkg_entry in affected:
        if not isinstance(pkg_entry, dict):
            continue
        ranges = pkg_entry.get("ranges")
        if isinstance(ranges, list):
            for r in ranges:
                if isinstance(r, dict):
                    collected.append(r)
    return collected


def _extract_references(entry: dict[str, Any]) -> list[dict[str, Any]]:
    refs = entry.get("references")
    if not isinstance(refs, list):
        return []
    return [ref for ref in refs if isinstance(ref, dict)]


def normalize_osv_response(raw_json: dict[str, Any]) -> list[NormalizedVulnerability] | None:
    """Normalize OSV /v1/query response; empty object '{}' means zero reported advisories."""
    vulns = raw_json.get("vulns")
    if vulns is None:
        return []
    if not isinstance(vulns, list):
        return None

    deduped: dict[str, NormalizedVulnerability] = {}
    for entry in vulns:
        if not isinstance(entry, dict):
            continue
        advisory_id = entry.get("id")
        if not isinstance(advisory_id, str) or not advisory_id.strip():
            continue
        clean_id = advisory_id.strip()[:128]
        if clean_id in deduped:
            continue

        raw_summary = entry.get("summary")
        summary = raw_summary.strip() if isinstance(raw_summary, str) and raw_summary.strip() else None

        deduped[clean_id] = NormalizedVulnerability(
            advisory_id=clean_id,
            summary=summary,
            severity=_extract_severity(entry),
            affected_ranges=_extract_affected_ranges(entry),
            references=_extract_references(entry),
        )

    return list(deduped.values())


def fetch_osv_vulnerabilities(
    client: httpx.Client,
    canonical_package_name: str,
    installed_version: str,
) -> tuple[ProviderFetchResult, list[NormalizedVulnerability] | None]:
    """Query OSV.dev for vulnerabilities with bounded next_page_token pagination."""
    merged_vulns: dict[str, NormalizedVulnerability] = {}
    all_raw_vulns: list[Any] = []
    page_token: str | None = None
    last_status_code: int | None = None

    for page_index in range(MAX_OSV_PAGES):
        payload: dict[str, Any] = {
            "package": {
                "name": canonical_package_name,
                "ecosystem": "PyPI",
            },
            "version": installed_version,
        }
        if page_token is not None:
            payload["page_token"] = page_token

        result = request_json_with_retries(
            client,
            provider="osv",
            method="POST",
            url=OSV_QUERY_URL,
            json_body=payload,
        )
        if not result.success:
            return result, None

        last_status_code = result.http_status_code
        if not isinstance(result.raw_json, dict):
            return (
                ProviderFetchResult(
                    provider="osv",
                    success=False,
                    status="invalid_response",
                    http_status_code=result.http_status_code,
                    error_message="osv returned an unexpected JSON structure.",
                ),
                None,
            )

        normalized = normalize_osv_response(result.raw_json)
        if normalized is None:
            return (
                ProviderFetchResult(
                    provider="osv",
                    success=False,
                    status="invalid_response",
                    http_status_code=result.http_status_code,
                    error_message="osv response contains invalid 'vulns' field.",
                ),
                None,
            )

        for vuln in normalized:
            merged_vulns.setdefault(vuln.advisory_id, vuln)

        raw_page_vulns = result.raw_json.get("vulns")
        if isinstance(raw_page_vulns, list):
            all_raw_vulns.extend(raw_page_vulns)

        next_token = result.raw_json.get("next_page_token")
        if not isinstance(next_token, str) or not next_token.strip():
            combined_raw: dict[str, Any] = (
                {"vulns": all_raw_vulns, "pages_fetched": page_index + 1}
                if page_index > 0
                else result.raw_json
            )
            return (
                ProviderFetchResult(
                    provider="osv",
                    success=True,
                    status="success",
                    http_status_code=last_status_code,
                    raw_json=combined_raw,
                ),
                list(merged_vulns.values()),
            )
        page_token = next_token.strip()

    # Never silently treat a truncated OSV response as a complete assessment.
    return (
        ProviderFetchResult(
            provider="osv",
            success=False,
            status="invalid_response",
            http_status_code=last_status_code,
            error_message=f"osv response exceeded maximum pagination limit ({MAX_OSV_PAGES} pages).",
        ),
        None,
    )

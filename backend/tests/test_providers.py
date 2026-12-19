import json

import httpx
import pytest

from app.services.providers.base import request_json_with_retries
from app.services.providers.github_provider import (
    fetch_github_repository,
    parse_github_owner_repo,
)
from app.services.providers.osv_provider import fetch_osv_vulnerabilities
from app.services.providers.pypi_provider import fetch_pypi_package


def _mock_client(handler) -> httpx.Client:
    return httpx.Client(transport=httpx.MockTransport(handler), follow_redirects=False)


# --- PyPI ---


def test_pypi_fetch_success_extracts_metadata_and_github_url() -> None:
    payload = {
        "info": {
            "name": "Pillow",
            "version": "11.0.0",
            "summary": "Python Imaging Library (Fork)",
            "project_urls": {
                "Homepage": "https://python-pillow.org",
                "Source": "https://github.com/python-pillow/Pillow.git",
            },
        },
        "releases": {
            "11.0.0": [
                {"upload_time_iso_8601": "2026-10-01T10:00:00Z"},
                {"upload_time_iso_8601": "2026-10-01T12:30:00Z"},
            ]
        },
    }
    with _mock_client(lambda req: httpx.Response(200, json=payload)) as client:
        res, meta = fetch_pypi_package(client, "pillow")

    assert res.success is True
    assert res.status == "success"
    assert res.http_status_code == 200
    assert meta is not None
    assert meta.latest_version == "11.0.0"
    assert meta.description == "Python Imaging Library (Fork)"
    assert meta.source_repository_url == "https://github.com/python-pillow/Pillow"
    assert meta.latest_release_date is not None
    assert meta.latest_release_date.hour == 12


def test_pypi_fetch_not_found() -> None:
    with _mock_client(lambda req: httpx.Response(404, text="Not Found")) as client:
        res, meta = fetch_pypi_package(client, "no-such-pkg-xyz")

    assert res.success is False
    assert res.status == "not_found"
    assert res.http_status_code == 404
    assert meta is None


def test_pypi_fetch_invalid_response_and_missing_info() -> None:
    with _mock_client(lambda req: httpx.Response(200, text="<html>oops</html>")) as client:
        res, meta = fetch_pypi_package(client, "pillow")
    assert res.success is False
    assert res.status == "invalid_response"
    assert meta is None

    with _mock_client(lambda req: httpx.Response(200, json={"releases": {}})) as client:
        res, meta = fetch_pypi_package(client, "pillow")
    assert res.success is False
    assert res.status == "invalid_response"
    assert meta is None


def test_pypi_fetch_missing_github_url_returns_none_repo() -> None:
    payload = {
        "info": {
            "version": "2.0.0",
            "summary": "No GitHub repo here",
            "project_urls": {"Homepage": "https://gitlab.example.org/team/pkg"},
        },
        "releases": {},
    }
    with _mock_client(lambda req: httpx.Response(200, json=payload)) as client:
        res, meta = fetch_pypi_package(client, "custom-pkg")

    assert res.success is True
    assert meta is not None
    assert meta.source_repository_url is None


# --- OSV ---


def test_osv_fetch_with_vulnerabilities_preserves_unknown_severity_and_dedupes() -> None:
    payload = {
        "vulns": [
            {
                "id": "GHSA-1111-2222",
                "summary": "Known high issue",
                "database_specific": {"severity": "high"},
                "affected": [{"ranges": [{"type": "ECOSYSTEM", "events": [{"introduced": "0"}]}]}],
                "references": [{"type": "ADVISORY", "url": "https://example.org/1"}],
            },
            {
                "id": "GHSA-1111-2222",  # duplicate advisory within same response
                "summary": "Duplicate",
            },
            {
                "id": "PYSEC-2026-9999",
                "summary": "No severity supplied",
                "severity": [{"type": "CVSS_V3", "score": "CVSS:3.1/AV:N/AC:L/PR:N/UI:N/S:U/C:H/I:H/A:H"}],
            },
        ]
    }
    captured_body = {}

    def handler(req: httpx.Request) -> httpx.Response:
        captured_body.update(json.loads(req.content.decode()))
        return httpx.Response(200, json=payload)

    with _mock_client(handler) as client:
        res, vulns = fetch_osv_vulnerabilities(client, "pillow", "9.0.0")

    assert captured_body == {"package": {"name": "pillow", "ecosystem": "PyPI"}, "version": "9.0.0"}
    assert res.success is True
    assert vulns is not None
    assert len(vulns) == 2
    by_id = {v.advisory_id: v for v in vulns}
    assert by_id["GHSA-1111-2222"].severity == "HIGH"
    # Never invent severity label from CVSS vector
    assert by_id["PYSEC-2026-9999"].severity is None


def test_osv_fetch_empty_clean_response() -> None:
    with _mock_client(lambda req: httpx.Response(200, json={})) as client:
        res, vulns = fetch_osv_vulnerabilities(client, "httpx", "0.28.0")

    assert res.success is True
    assert res.status == "success"
    assert vulns == []


def test_osv_fetch_timeout_and_upstream_failure() -> None:
    def timeout_handler(req: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("timed out")

    with _mock_client(timeout_handler) as client:
        res, vulns = fetch_osv_vulnerabilities(client, "pillow", "9.0.0")
    assert res.success is False
    assert res.status == "timeout"
    assert vulns is None

    with _mock_client(lambda req: httpx.Response(503, text="unavailable")) as client:
        res, vulns = fetch_osv_vulnerabilities(client, "pillow", "9.0.0")
    assert res.success is False
    assert res.status == "upstream_error"
    assert res.http_status_code == 503
    assert vulns is None


# --- GitHub ---


@pytest.mark.parametrize(
    ("url", "expected"),
    [
        ("https://github.com/python-pillow/Pillow", ("python-pillow", "Pillow")),
        ("https://github.com/psf/requests.git", ("psf", "requests")),
        ("https://www.github.com/pallets/flask/issues", ("pallets", "flask")),
        ("http://evil.example/psf/requests", None),
        ("https://github.com@evil.example/psf/requests", None),
        ("https://github.com:8443/psf/requests", None),
        ("https://github.com/sponsors/psf", None),
        ("https://github.com/../etc/passwd", None),
        ("javascript:alert(1)", None),
        (None, None),
    ],
)
def test_parse_github_owner_repo_validates_strictly(url, expected) -> None:
    assert parse_github_owner_repo(url) == expected


def test_github_fetch_success_and_fixed_api_host() -> None:
    seen_urls: list[str] = []
    seen_auth: list[str | None] = []

    def handler(req: httpx.Request) -> httpx.Response:
        seen_urls.append(str(req.url))
        seen_auth.append(req.headers.get("authorization"))
        return httpx.Response(
            200,
            json={
                "html_url": "https://github.com/python-pillow/Pillow",
                "stargazers_count": 12500,
                "forks_count": 2300,
                "open_issues_count": 110,
                "pushed_at": "2026-12-01T08:00:00Z",
                "archived": False,
            },
        )

    with _mock_client(handler) as client:
        res, health = fetch_github_repository(
            client,
            "https://github.com/python-pillow/Pillow.git",
            github_token="ghp_test_secret_token",
        )

    assert seen_urls == ["https://api.github.com/repos/python-pillow/Pillow"]
    assert seen_auth == ["Bearer ghp_test_secret_token"]
    assert res.success is True
    assert health is not None
    assert health.stars == 12500
    assert health.forks == 2300
    assert health.open_issues == 110
    assert health.archived is False
    assert "ghp_test_secret_token" not in json.dumps(res.raw_json)


def test_github_fetch_rate_limited() -> None:
    def handler(req: httpx.Request) -> httpx.Response:
        return httpx.Response(
            403,
            headers={"X-RateLimit-Remaining": "0"},
            json={"message": "API rate limit exceeded"},
        )

    with _mock_client(handler) as client:
        res, health = fetch_github_repository(client, "https://github.com/psf/requests")

    assert res.success is False
    assert res.status == "rate_limited"
    assert res.http_status_code == 403
    assert health is None


def test_github_fetch_invalid_url_returns_not_applicable_without_http_call() -> None:
    called = False

    def handler(req: httpx.Request) -> httpx.Response:
        nonlocal called
        called = True
        return httpx.Response(200, json={})

    with _mock_client(handler) as client:
        res, health = fetch_github_repository(client, "https://evil.internal/metadata/latest")

    assert called is False
    assert res.success is False
    assert res.status == "not_applicable"
    assert health is None


# --- Shared HTTP safety controls ---


def test_redirect_is_rejected_without_following() -> None:
    with _mock_client(
        lambda req: httpx.Response(302, headers={"Location": "http://169.254.169.254/latest"})
    ) as client:
        res = request_json_with_retries(
            client,
            provider="pypi",
            method="GET",
            url="https://pypi.org/pypi/pillow/json",
            max_retries=0,
        )

    assert res.success is False
    assert res.status == "invalid_response"
    assert res.http_status_code == 302


def test_response_size_limit_is_enforced() -> None:
    huge = json.dumps({"info": {"summary": "x" * 4096}})
    with _mock_client(lambda req: httpx.Response(200, content=huge)) as client:
        res = request_json_with_retries(
            client,
            provider="pypi",
            method="GET",
            url="https://pypi.org/pypi/pillow/json",
            max_retries=0,
            max_response_bytes=1024,
        )

    assert res.success is False
    assert res.status == "response_too_large"

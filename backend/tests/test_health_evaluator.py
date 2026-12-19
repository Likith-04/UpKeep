from datetime import UTC, datetime, timedelta

from app.services.health_evaluator import (
    evaluate_dependency_health,
    evaluate_version_freshness,
)


def test_version_freshness_uses_pep440_not_string_order() -> None:
    # String compare would wrongly say "9.0.0" > "10.0.0"
    assert evaluate_version_freshness(installed_version="9.0.0", latest_version="10.0.0") == "update_available"
    assert evaluate_version_freshness(installed_version="1.0", latest_version="1.0.0") == "up_to_date"
    assert evaluate_version_freshness(installed_version="2.1.0", latest_version="2.0.9") == "ahead_of_latest"
    assert evaluate_version_freshness(installed_version="1.0.0", latest_version=None) == "unknown"
    assert evaluate_version_freshness(installed_version="1.0.0", latest_version="invalid!!!") == "unknown"


def test_health_unknown_security_never_looks_clean() -> None:
    result = evaluate_dependency_health(
        installed_version="11.0.0",
        osv_succeeded=False,
        vulnerability_count=0,
        latest_version="11.0.0",
        github_available=True,
        archived=False,
        last_pushed_at=datetime.now(UTC),
    )
    assert result.security == "unknown"
    assert result.vulnerability_count is None
    assert result.overall_indicator == "incomplete_assessment"


def test_health_vulnerabilities_override_healthy_freshness_and_maintenance() -> None:
    result = evaluate_dependency_health(
        installed_version="11.0.0",
        osv_succeeded=True,
        vulnerability_count=2,
        latest_version="11.0.0",
        github_available=True,
        archived=False,
        last_pushed_at=datetime.now(UTC),
    )
    assert result.security == "vulnerabilities_detected"
    assert result.vulnerability_count == 2
    assert result.overall_indicator == "needs_attention"


def test_health_maintenance_archived_inactive_and_unknown() -> None:
    now = datetime(2026, 12, 19, tzinfo=UTC)

    archived = evaluate_dependency_health(
        installed_version="1.0.0",
        osv_succeeded=True,
        vulnerability_count=0,
        latest_version="1.0.0",
        github_available=True,
        archived=True,
        last_pushed_at=now - timedelta(days=10),
        now=now,
    )
    assert archived.repository_maintenance == "archived"
    assert archived.overall_indicator == "monitor"

    inactive = evaluate_dependency_health(
        installed_version="1.0.0",
        osv_succeeded=True,
        vulnerability_count=0,
        latest_version="1.0.0",
        github_available=True,
        archived=False,
        last_pushed_at=now - timedelta(days=400),
        inactivity_threshold_days=365,
        now=now,
    )
    assert inactive.repository_maintenance == "inactive"
    assert inactive.overall_indicator == "monitor"

    healthy = evaluate_dependency_health(
        installed_version="1.0.0",
        osv_succeeded=True,
        vulnerability_count=0,
        latest_version="1.0.0",
        github_available=True,
        archived=False,
        last_pushed_at=now - timedelta(days=5),
        inactivity_threshold_days=365,
        now=now,
    )
    assert healthy.repository_maintenance == "recently_active"
    assert healthy.overall_indicator == "healthy"


def test_empty_osv_when_pypi_failed_is_unknown_not_clean() -> None:
    result = evaluate_dependency_health(
        installed_version="1.0.0",
        osv_succeeded=True,
        vulnerability_count=0,
        latest_version=None,
        github_available=False,
        archived=None,
        last_pushed_at=None,
        pypi_succeeded=False,
    )
    assert result.security == "unknown"
    assert result.vulnerability_count is None
    assert result.overall_indicator == "incomplete_assessment"


def test_real_vulnerabilities_still_reported_even_if_pypi_failed() -> None:
    result = evaluate_dependency_health(
        installed_version="9.0.0",
        osv_succeeded=True,
        vulnerability_count=3,
        latest_version=None,
        github_available=False,
        archived=None,
        last_pushed_at=None,
        pypi_succeeded=False,
    )
    assert result.security == "vulnerabilities_detected"
    assert result.vulnerability_count == 3
    assert result.overall_indicator == "needs_attention"

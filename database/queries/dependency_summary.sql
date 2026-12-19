-- UPkeep V1 — SQL JOIN & Aggregate Demonstration Queries
--
-- Purpose:
--   Demonstrate workspace-scoped ownership joins, latest-scan lookup without
--   dropping unscanned dependencies, and accurate vulnerability counts without
--   fan-out double-counting across one-to-many tables.
--
-- Expected parameters (when running via psql):
--   -v org_slug="'local-workspace'" -v team_slug="'default'"
--
-- Supporting indexes (from migrations 0001 and 0002):
--   - uq_organizations_slug                  (organizations.slug)
--   - uq_teams_organization_id_slug          (teams.organization_id, teams.slug)
--   - ix_dependencies_team_id                (dependencies.team_id)
--   - ix_dependencies_organization_id        (dependencies.organization_id)
--   - ix_scan_runs_dependency_started_at     (scan_runs.dependency_id, started_at DESC)
--   - ix_raw_api_responses_scan_run_provider (raw_api_responses.scan_run_id, provider)
--   - uq_package_metadata_scan_run_id        (package_metadata.scan_run_id)
--   - uq_repository_health_scan_run_id       (repository_health.scan_run_id)
--   - ix_vulnerabilities_scan_run_id         (vulnerabilities.scan_run_id)

-- =============================================================================
-- Query 1: Team dependency inventory with latest scan & safe vulnerability count
-- =============================================================================
-- What it returns:
--   One row per dependency belonging to the specified organization + team,
--   enriched with its most recent scan status/timestamps, PyPI latest_version,
--   GitHub stars/last_pushed_at, OSV lookup outcome, and vulnerability count.
--
-- Why each JOIN is required:
--   - INNER JOIN teams / organizations: enforces workspace ownership scope.
--   - LEFT JOIN LATERAL scan_runs: selects at most 1 latest scan per dependency
--     while preserving dependencies that have never been scanned.
--   - LEFT JOIN package_metadata / repository_health: 1-to-0..1 per scan_run
--     (guaranteed by UNIQUE(scan_run_id)), so no row multiplication occurs.
--   - LEFT JOIN raw_api_responses (provider='osv'): distinguishes a clean OSV
--     lookup (success=TRUE, 0 vulnerabilities) from an OSV failure (success=FALSE
--     or NULL), preventing silent false negatives.
--   - LEFT JOIN pre-aggregated vuln_counts CTE: aggregates vulnerabilities per
--     scan_run_id BEFORE joining, eliminating any double-counting risk even if
--     additional one-to-many tables are joined later.
--
-- NULL semantics:
--   - latest_scan_id / latest_scan_status IS NULL => never scanned yet.
--   - known_vulnerability_count IS NULL           => unknown (never scanned OR
--                                                    OSV lookup did not succeed).
--   - known_vulnerability_count = 0               => OSV succeeded with 0 advisories.

WITH vuln_counts AS (
    SELECT
        v.scan_run_id,
        COUNT(v.id)::INTEGER AS vuln_count
    FROM vulnerabilities AS v
    GROUP BY v.scan_run_id
)
SELECT
    o.slug                                  AS organization_slug,
    t.slug                                  AS team_slug,
    d.id                                    AS dependency_id,
    d.package_name,
    d.normalized_package_name,
    d.installed_version,
    d.canonical_version,
    ls.id                                   AS latest_scan_id,
    ls.status                               AS latest_scan_status,
    ls.started_at                           AS latest_scan_started_at,
    ls.completed_at                         AS latest_scan_completed_at,
    pm.latest_version,
    rh.stars                                AS github_stars,
    rh.last_pushed_at                       AS github_last_pushed_at,
    pypi_raw.success                        AS pypi_lookup_succeeded,
    osv_raw.success                         AS osv_lookup_succeeded,
    CASE
        WHEN ls.id IS NULL THEN NULL
        WHEN osv_raw.success IS DISTINCT FROM TRUE THEN NULL
        WHEN COALESCE(vc.vuln_count, 0) > 0 THEN vc.vuln_count
        WHEN pypi_raw.success IS DISTINCT FROM TRUE THEN NULL
        ELSE 0
    END                                     AS known_vulnerability_count
FROM dependencies AS d
INNER JOIN teams AS t
    ON t.id = d.team_id
   AND t.organization_id = d.organization_id
INNER JOIN organizations AS o
    ON o.id = d.organization_id
LEFT JOIN LATERAL (
    SELECT sr.id, sr.status, sr.started_at, sr.completed_at
    FROM scan_runs AS sr
    WHERE sr.dependency_id = d.id
    ORDER BY sr.started_at DESC, sr.id DESC
    LIMIT 1
) AS ls ON TRUE
LEFT JOIN package_metadata AS pm
    ON pm.scan_run_id = ls.id
LEFT JOIN repository_health AS rh
    ON rh.scan_run_id = ls.id
LEFT JOIN raw_api_responses AS pypi_raw
    ON pypi_raw.scan_run_id = ls.id
   AND pypi_raw.provider = 'pypi'
LEFT JOIN raw_api_responses AS osv_raw
    ON osv_raw.scan_run_id = ls.id
   AND osv_raw.provider = 'osv'
LEFT JOIN vuln_counts AS vc
    ON vc.scan_run_id = ls.id
WHERE o.slug = 'local-workspace'
  AND t.slug = 'default'
ORDER BY d.normalized_package_name ASC, d.canonical_version ASC, d.id ASC;


-- =============================================================================
-- Query 2: Workspace dashboard summary (counts without double-counting)
-- =============================================================================
-- What it returns:
--   Single aggregate row summarizing total dependencies, scanned vs unscanned
--   dependencies, dependencies with known vulnerabilities, clean OSV scans,
--   and dependencies with unknown/unavailable security status.

WITH latest_scans AS (
    SELECT
        d.id AS dependency_id,
        ls.id AS scan_run_id
    FROM dependencies AS d
    INNER JOIN teams AS t
        ON t.id = d.team_id
       AND t.organization_id = d.organization_id
    INNER JOIN organizations AS o
        ON o.id = d.organization_id
    LEFT JOIN LATERAL (
        SELECT sr.id
        FROM scan_runs AS sr
        WHERE sr.dependency_id = d.id
        ORDER BY sr.started_at DESC, sr.id DESC
        LIMIT 1
    ) AS ls ON TRUE
    WHERE o.slug = 'local-workspace'
      AND t.slug = 'default'
),
scan_security AS (
    SELECT
        l.dependency_id,
        l.scan_run_id,
        pypi_raw.success AS pypi_succeeded,
        osv_raw.success AS osv_succeeded,
        COALESCE(vc.vuln_count, 0) AS vuln_count
    FROM latest_scans AS l
    LEFT JOIN raw_api_responses AS pypi_raw
        ON pypi_raw.scan_run_id = l.scan_run_id
       AND pypi_raw.provider = 'pypi'
    LEFT JOIN raw_api_responses AS osv_raw
        ON osv_raw.scan_run_id = l.scan_run_id
       AND osv_raw.provider = 'osv'
    LEFT JOIN (
        SELECT scan_run_id, COUNT(id)::INTEGER AS vuln_count
        FROM vulnerabilities
        GROUP BY scan_run_id
    ) AS vc
        ON vc.scan_run_id = l.scan_run_id
)
SELECT
    COUNT(*)::INTEGER AS total_dependencies,
    COUNT(*) FILTER (WHERE scan_run_id IS NULL)::INTEGER AS never_scanned,
    COUNT(*) FILTER (WHERE osv_succeeded IS TRUE AND vuln_count > 0)::INTEGER AS with_known_vulnerabilities,
    COUNT(*) FILTER (WHERE pypi_succeeded IS TRUE AND osv_succeeded IS TRUE AND vuln_count = 0)::INTEGER AS osv_clean,
    COUNT(*) FILTER (
        WHERE scan_run_id IS NOT NULL
          AND (
              osv_succeeded IS DISTINCT FROM TRUE
              OR (vuln_count = 0 AND pypi_succeeded IS DISTINCT FROM TRUE)
          )
    )::INTEGER AS security_unknown
FROM scan_security;

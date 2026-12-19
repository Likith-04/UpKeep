-- UPkeep V1 Development Seed Data (SYNTHETIC DEMO DATA — NOT REAL API RESULTS)
-- Safe to run multiple times (idempotent ON CONFLICT DO NOTHING).
-- Run manually ONLY against upkeep_dev (never production):
--   psql -h localhost -p 5432 -U upkeep_dev_user -d upkeep_dev -f ../database/seed.sql

BEGIN;

-- 1. Controlled development workspace organization & team
--    Required by the temporary V1 dev dependency endpoints (POST/GET /api/dependencies).
INSERT INTO organizations (id, name, slug)
VALUES ('00000000-0000-4000-8000-000000000001', 'UPkeep Local Workspace', 'local-workspace')
ON CONFLICT (slug) DO NOTHING;

INSERT INTO teams (id, organization_id, name, slug)
VALUES (
    '00000000-0000-4000-8000-000000000010',
    '00000000-0000-4000-8000-000000000001',
    'Default Team',
    'default'
)
ON CONFLICT (organization_id, slug) DO NOTHING;

-- 2. Synthetic sample dependency record (no fabricated scan results inserted)
INSERT INTO dependencies (
    id,
    organization_id,
    team_id,
    package_name,
    normalized_package_name,
    ecosystem,
    installed_version,
    canonical_version
)
VALUES (
    '00000000-0000-4000-8000-000000000100',
    '00000000-0000-4000-8000-000000000001',
    '00000000-0000-4000-8000-000000000010',
    'pillow',
    'pillow',
    'PyPI',
    '9.0.0',
    '9'
)
ON CONFLICT (team_id, ecosystem, normalized_package_name, canonical_version) DO NOTHING;

COMMIT;

"""Local CLI helper for attaching assessor/user roles in an organization.

Requires the user to have signed in with Google (or exist in the `users` table).
No hardcoded passwords or unauthenticated HTTP bypass routes exist.

Usage:
    cd backend && .venv/bin/python -m app.cli_assessor \
        --email assessor@example.com --org-slug local-workspace --team-slug default --role member
"""

import argparse
import json

from sqlalchemy import select

from app.database.session import get_session_factory
from app.models import Organization, Team
from app.services.auth_service import assign_org_member


def main() -> None:
    parser = argparse.ArgumentParser(description="Assign a UPkeep organization/team role.")
    parser.add_argument("--email", required=True, help="Existing user email in UPkeep")
    parser.add_argument("--org-slug", required=True, help="Target organization slug")
    parser.add_argument("--team-slug", required=True, help="Target team slug within the org")
    parser.add_argument("--role", required=True, choices=["admin", "manager", "member"])
    args = parser.parse_args()

    with get_session_factory()() as session:
        org = session.scalar(select(Organization).where(Organization.slug == args.org_slug))
        if org is None:
            raise SystemExit(f"Organization slug '{args.org_slug}' not found.")
        team = session.scalar(
            select(Team).where(Team.organization_id == org.id, Team.slug == args.team_slug)
        )
        if team is None:
            raise SystemExit(f"Team slug '{args.team_slug}' not found in '{args.org_slug}'.")
        member = assign_org_member(
            session,
            organization_id=org.id,
            email=args.email,
            role=args.role,
            team_ids=[team.id],
        )
        print(json.dumps(member.model_dump(mode="json"), indent=2))


if __name__ == "__main__":
    main()

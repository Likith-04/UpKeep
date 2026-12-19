"""Local CLI entry point for running one bounded automated dependency scan batch.

Usage:
    cd backend && .venv/bin/python -m app.cli_scan
"""

import json

from app.core.logging_config import configure_logging
from app.services.scheduler_service import run_scheduled_scans


def main() -> None:
    configure_logging()
    summary = run_scheduled_scans()
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()

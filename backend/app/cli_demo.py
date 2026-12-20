"""Explicit CLI for provisioning and managing restricted UPkeep demo accounts.

Passwords are read from environment variables (or an ignored --env-file such as .env.demo)
and are never hardcoded, committed, or printed.

Usage:
    python -m app.cli_demo provision --env-file .env.demo [--expires-days 30] [--scan]
    python -m app.cli_demo rotate-passwords --env-file .env.demo [--expires-days 30]
    python -m app.cli_demo disable
    python -m app.cli_demo enable [--expires-days 30]
    python -m app.cli_demo status
"""

import argparse
import json
import os
from pathlib import Path

from app.core.logging_config import configure_logging
from app.database.session import get_session_factory
from app.services.demo_provision_service import (
    DEMO_PASSWORD_ENV_KEYS,
    get_demo_status,
    provision_demo_environment,
    rotate_demo_passwords,
    set_demo_accounts_active,
)


def _load_env_file(path: str | None) -> dict[str, str]:
    values: dict[str, str] = {}
    if path:
        env_path = Path(path)
        if not env_path.exists():
            raise SystemExit(f"Env file not found: {path}")
        for line in env_path.read_text(encoding="utf-8").splitlines():
            stripped = line.strip()
            if not stripped or stripped.startswith("#") or "=" not in stripped:
                continue
            k, v = stripped.split("=", 1)
            values[k.strip()] = v.strip()

    passwords: dict[str, str] = {}
    for email, env_key in DEMO_PASSWORD_ENV_KEYS.items():
        val = os.environ.get(env_key) or values.get(env_key)
        if val:
            passwords[email] = val
    return passwords


def main() -> None:
    configure_logging()
    parser = argparse.ArgumentParser(description="Manage UPkeep demo assessor sandbox.")
    sub = parser.add_subparsers(dest="command", required=True)

    p_prov = sub.add_parser("provision", help="Idempotently provision demo org, teams, accounts, and deps.")
    p_prov.add_argument("--env-file", default=None, help="Ignored env file containing DEMO_*_PASSWORD keys.")
    p_prov.add_argument("--expires-days", type=int, default=None)
    p_prov.add_argument("--production", action="store_true", help="Enforce strict password policy.")
    p_prov.add_argument("--scan", action="store_true", help="Run real initial scans against providers.")

    p_rot = sub.add_parser("rotate-passwords", help="Explicitly rotate demo account passwords.")
    p_rot.add_argument("--env-file", default=None)
    p_rot.add_argument("--expires-days", type=int, default=None)
    p_rot.add_argument("--production", action="store_true")

    sub.add_parser("disable", help="Disable all demo accounts immediately.")

    p_en = sub.add_parser("enable", help="Re-enable demo accounts.")
    p_en.add_argument("--expires-days", type=int, default=None)

    sub.add_parser("status", help="Inspect demo sandbox status without revealing secrets.")

    args = parser.parse_args()
    factory = get_session_factory()

    with factory() as session:
        if args.command == "provision":
            passwords = _load_env_file(args.env_file)
            result = provision_demo_environment(
                session,
                passwords=passwords,
                expires_days=args.expires_days,
                strict_password_policy=True if args.production else None,
                run_scans=args.scan,
            )
        elif args.command == "rotate-passwords":
            passwords = _load_env_file(args.env_file)
            result = rotate_demo_passwords(
                session,
                passwords=passwords,
                expires_days=args.expires_days,
                strict_password_policy=True if args.production else None,
            )
        elif args.command == "disable":
            result = set_demo_accounts_active(session, active=False)
        elif args.command == "enable":
            result = set_demo_accounts_active(
                session, active=True, expires_days=args.expires_days
            )
        else:
            result = get_demo_status(session)

    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()

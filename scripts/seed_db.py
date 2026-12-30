#!/usr/bin/env python3
"""Idempotently load synthetic seed data into PostgreSQL."""

import argparse
import json
import sys
from pathlib import Path

ROOT_DIR = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT_DIR / "backend"))

from app.core.config import get_settings  # noqa: E402
from app.database.session import get_session_factory  # noqa: E402
from app.seed.loader import load_seed_dataset, reset_database_tables  # noqa: E402


def main() -> None:
    parser = argparse.ArgumentParser(description="Seed SWIFTSHIP PostgreSQL database.")
    parser.add_argument(
        "--seed-dir",
        type=Path,
        default=ROOT_DIR / "data" / "seed",
        help="Directory containing generated seed JSON files.",
    )
    parser.add_argument(
        "--reset",
        action="store_true",
        help="Truncate existing tables before seeding (requires --confirm-reset).",
    )
    parser.add_argument(
        "--confirm-reset",
        action="store_true",
        help="Explicit confirmation required when --reset is specified.",
    )
    args = parser.parse_args()

    settings = get_settings()
    if args.reset:
        if not args.confirm_reset:
            raise SystemExit(
                "Refusing to reset database without explicit --confirm-reset flag."
            )
        if settings.app_env == "production":
            raise SystemExit("Refusing to reset database when APP_ENV=production.")
        db_url = settings.effective_database_url()
        if "supabase" in db_url.lower():
            raise SystemExit("Refusing to reset a Supabase database from seed script.")

    session_factory = get_session_factory()
    with session_factory() as session:
        with session.begin():
            if args.reset:
                reset_database_tables(session)
            summary = load_seed_dataset(session, args.seed_dir)

    print(
        json.dumps(
            {
                "policies_inserted": summary.policies_inserted,
                "batches": [b.__dict__ for b in summary.batches],
            },
            indent=2,
        )
    )


if __name__ == "__main__":
    main()

"""Admin CLI script to generate VoxaKH Studio license keys (`VOXAKH-XXXX-XXXX-XXXX`) and insert into Supabase.

Supabase table schema SQL:
    CREATE TABLE IF NOT EXISTS licenses (
      id uuid DEFAULT gen_random_uuid() PRIMARY KEY,
      license_key text UNIQUE NOT NULL,
      plan text NOT NULL DEFAULT 'monthly',
      status text NOT NULL DEFAULT 'active',
      device_id text,
      expires_at timestamptz,
      created_at timestamptz DEFAULT now()
    );
"""

import argparse
from datetime import datetime, timedelta, timezone
from pathlib import Path
import secrets
import sys

BACKEND_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BACKEND_DIR))

from supabase import create_client
from app.config import settings

_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def generate_license_key() -> str:
    """Generate a readable license key formatted as VOXAKH-XXXX-XXXX-XXXX."""
    groups = [
        "".join(secrets.choice(_ALPHABET) for _ in range(4))
        for _ in range(3)
    ]
    return "VOXAKH-" + "-".join(groups)


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate VoxaKH Studio license keys.")
    parser.add_argument(
        "--plan",
        choices=["monthly", "lifetime"],
        default="monthly",
        help="Subscription plan: monthly ($5-$10) or lifetime ($25-$35).",
    )
    parser.add_argument(
        "--days",
        type=int,
        default=30,
        help="Validity duration in days for monthly plan (default: 30).",
    )
    parser.add_argument(
        "--count",
        type=int,
        default=1,
        help="Number of keys to generate.",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Generate and print keys locally without writing to Supabase.",
    )
    args = parser.parse_args()

    expires_at = None
    if args.plan == "monthly":
        expires_at = (
            datetime.now(timezone.utc) + timedelta(days=max(1, args.days))
        ).isoformat()

    records = [
        {
            "license_key": generate_license_key(),
            "plan": args.plan,
            "status": "active",
            "device_id": None,
            "expires_at": expires_at,
        }
        for _ in range(max(1, args.count))
    ]

    if args.dry_run:
        for rec in records:
            print(f"[DRY-RUN] {rec['license_key']} | plan={rec['plan']} | expires_at={rec['expires_at']}")
        return 0

    url = (settings.supabase_url or "").strip()
    key = (
        settings.supabase_secret_key
        or settings.supabase_anon_key
        or settings.supabase_publishable_key
        or ""
    ).strip()
    if not url or not key:
        print("ERROR: SUPABASE_URL and SUPABASE_SECRET_KEY/ANON_KEY must be set in backend/.env", file=sys.stderr)
        return 1

    client = create_client(url, key)
    client.table("licenses").insert(records).execute()
    for rec in records:
        print(f"[CREATED] {rec['license_key']} | plan={rec['plan']} | expires_at={rec['expires_at'] or 'NEVER'}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

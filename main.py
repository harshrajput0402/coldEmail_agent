"""CLI entry point.  Usage:  uv run main.py --dry-run"""
import argparse
import csv
import time

import store
from agent import run_agent

VALID_ROLES = {"hr", "manager", "peer"}


def main() -> None:
    p = argparse.ArgumentParser(description="Cold email agent")
    p.add_argument("--contacts", default="contacts.csv", help="CSV file of recipients")
    p.add_argument("--dry-run", action="store_true", help="draft and preview only, never send")
    p.add_argument("--limit", type=int, default=5, help="max contacts to process this run")
    p.add_argument("--delay", type=int, default=5, help="seconds to wait between contacts")
    args = p.parse_args()

    with open(args.contacts, newline="", encoding="utf-8") as f:
        contacts = list(csv.DictReader(f))

    processed = 0
    for c in contacts:
        email = (c.get("email") or "").strip()
        role = (c.get("role") or "").strip().lower()
        c["email"], c["role"] = email, role

        if role not in VALID_ROLES:
            print(f"Skipping {email}: role '{role}' must be one of {sorted(VALID_ROLES)}")
            continue
        if store.already_sent(email):
            print(f"Skipping {email}: already emailed.")
            continue
        if processed >= args.limit:
            print(f"Reached --limit {args.limit}. Run again later.")
            break

        status = run_agent(c, dry_run=args.dry_run)
        print(f"-> {email}: {status}")
        processed += 1
        time.sleep(args.delay)  # be kind to free-tier rate limits


if __name__ == "__main__":
    main()

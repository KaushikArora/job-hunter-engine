"""Stage 6 CLI: Discover/enrich recruiter contacts for SHORTLISTED & READY_TO_SEND roles.

Examples:
  python enrich.py
  python enrich.py --set ff8e05b5ba64 --name "Priya Sharma" --email "priya@flipkart.com"
  python enrich.py --bulk-import contacts.csv
"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

from engine.contact_finder import bulk_import_contacts, run_contact_discovery, set_contact


ROOT = Path(__file__).resolve().parent
TRACKER_CSV = ROOT / "data" / "jobs_tracker.csv"
QUEUE_MD = ROOT / "data" / "find_contacts_today.md"


def main() -> int:
    parser = argparse.ArgumentParser(description="Find and attach recruiter contacts to shortlisted jobs")
    parser.add_argument("--tracker", type=Path, default=TRACKER_CSV)
    parser.add_argument("--queue-md", type=Path, default=QUEUE_MD)
    parser.add_argument("--set", dest="set_job_id", type=str, default=None, help="Set contact for a specific job_id")
    parser.add_argument("--name", type=str, default="", help="Contact full name (used with --set)")
    parser.add_argument("--email", type=str, default="", help="Contact email (used with --set)")
    parser.add_argument("--bulk-import", type=Path, default=None, help="Bulk import job_id,name,email from CSV")
    args = parser.parse_args()

    try:
        if args.set_job_id:
            if not args.email:
                print("[ERROR] --email is required when using --set", file=sys.stderr)
                return 1
            ok = set_contact(args.tracker, args.set_job_id, args.name, args.email)
            if not ok:
                print(f"[ERROR] job_id not found: {args.set_job_id}", file=sys.stderr)
                return 1
            print(f"[DONE] Saved contact for [{args.set_job_id}]: {args.name or '(no name)'} <{args.email}>")
            return 0

        if args.bulk_import:
            matched, missed = bulk_import_contacts(args.tracker, args.bulk_import)
            print(f"[DONE] Bulk import: updated {matched} job(s), skipped {missed} row(s).")
            return 0

        stats = run_contact_discovery(args.tracker, args.queue_md)
        print(
            f"[DONE] Contact discovery -> JD emails: {stats['found_jd']} | "
            f"Hunter.io: {stats['found_hunter']} | "
            f"Queued in {args.queue_md}: {stats['queued']}"
        )
        return 0
    except Exception as exc:
        print(f"[ERROR] enrich.py failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

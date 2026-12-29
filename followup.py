"""5-6 Day Automated Follow-Up Engine (same Gmail thread).

Checks rows where status == 'SENT', followup_count == 0, and sent_at >= 5 days ago.
If the recipient already replied in that Gmail thread, marks status = 'REPLIED' and skips.
Otherwise drafts (default) or sends a short, polite 3-sentence follow-up in-thread.

Usage:
  python followup.py --mode draft
  python followup.py --mode send
  python followup.py --dry-run
"""

from __future__ import annotations

import argparse
import csv
from datetime import datetime, timedelta, timezone
from pathlib import Path
import random
import sys
import time
from typing import Dict, List

from engine.gmail_engine import build_gmail_service, get_thread_status, send_or_draft_email
from scrapers.models import CSV_COLUMNS
from scrapers.storage import ensure_tracker_exists
from scrapers.text_utils import load_json_config


ROOT = Path(__file__).resolve().parent
TRACKER_CSV = ROOT / "data" / "jobs_tracker.csv"
CONFIG_DIR = ROOT / "config"


def _load_rows(csv_path: Path) -> List[Dict[str, str]]:
    ensure_tracker_exists(csv_path)
    with csv_path.open("r", newline="", encoding="utf-8") as fh:
        return [dict(r) for r in csv.DictReader(fh)]


def _save_rows(csv_path: Path, rows: List[Dict[str, str]]) -> None:
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        for row in rows:
            writer.writerow({col: str(row.get(col, "")) for col in CSV_COLUMNS})


def _parse_iso(ts: str) -> datetime | None:
    if not ts:
        return None
    try:
        dt = datetime.fromisoformat(ts.replace("Z", "+00:00"))
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except Exception:
        return None


def _build_followup_body(row: Dict[str, str], profile: Dict) -> str:
    cand_name = profile.get("candidate", {}).get("name", "Kaushik Arora")
    contact_name = " ".join((row.get("contact_name") or "").split())
    greeting = f"Hi {contact_name.split()[0]}," if contact_name else f"Hi {row.get('company', 'there')} Team,"
    title = row.get("title", "the role")
    company = row.get("company", "your team")

    return (
        f"{greeting}\n\n"
        f"Following up briefly on my note from last week about the {title} opening at {company}. "
        f"I am still very interested and happy to share any extra details or work samples if helpful. "
        f"Let me know if there is a better person on the team to reach out to.\n\n"
        f"Thanks,\n"
        f"{cand_name}"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Send/draft 5-day threaded Gmail follow-ups")
    parser.add_argument("--mode", choices=["draft", "send"], default="draft")
    parser.add_argument("--days", type=int, default=5, help="Minimum days since initial send (default: 5)")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--tracker", type=Path, default=TRACKER_CSV)
    args = parser.parse_args()

    rows = _load_rows(args.tracker)
    profile = load_json_config(CONFIG_DIR / "profile.json")
    my_email = profile.get("candidate", {}).get("email", "")
    cutoff = datetime.now(timezone.utc) - timedelta(days=args.days)

    due = []
    for row in rows:
        if row.get("status") != "SENT":
            continue
        if int(row.get("followup_count") or "0") != 0:
            continue
        sent_dt = _parse_iso(row.get("sent_at", ""))
        if sent_dt and sent_dt <= cutoff and row.get("gmail_thread_id") and row.get("contact_email"):
            due.append(row)

    print(f"[INFO] Follow-ups due (>= {args.days} days, SENT, followup_count=0): {len(due)}")
    if not due:
        return 0

    if args.dry_run:
        for row in due:
            print(f"  [DRY-RUN] Would check thread & follow up: {row.get('company')} -> {row.get('contact_email')}")
        return 0

    try:
        service = build_gmail_service()
    except Exception as exc:
        print(f"[ERROR] Gmail auth failed: {exc}", file=sys.stderr)
        return 1

    sent_count = 0
    replied_count = 0

    for row in due:
        thread_id = row["gmail_thread_id"]
        try:
            replied, last_rfc_id, refs = get_thread_status(service, thread_id, my_email=my_email)
            if replied:
                row["status"] = "REPLIED"
                replied_count += 1
                print(f"  [REPLIED] Skipping follow-up for {row.get('company')} ({row.get('contact_email')})")
                continue

            if sent_count > 0 and args.mode == "send":
                delay = random.randint(120, 300)
                print(f"[INFO] Sleeping {delay}s before next follow-up...")
                time.sleep(delay)

            subject = f"Re: {row.get('title', 'Application')} at {row.get('company', '')} / {profile.get('candidate', {}).get('name', 'Kaushik Arora')}"
            body = _build_followup_body(row, profile)
            send_or_draft_email(
                service=service,
                to_email=row["contact_email"].strip(),
                subject=subject,
                body=body,
                mode=args.mode,
                thread_id=thread_id,
                in_reply_to=last_rfc_id,
                references=refs,
            )
            row["followup_count"] = "1"
            row["followup_sent_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
            sent_count += 1
            print(f"  [FOLLOWUP-{args.mode.upper()}] {row.get('company')} -> {row.get('contact_email')}")
        except Exception as exc:
            print(f"  [ERROR] Follow-up failed for [{row.get('job_id')}]: {exc}", file=sys.stderr)

    _save_rows(args.tracker, rows)
    print(f"[DONE] Follow-ups processed: {sent_count} | Marked REPLIED: {replied_count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

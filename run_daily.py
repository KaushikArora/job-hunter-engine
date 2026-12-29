"""Daily orchestrator: ingest --all -> match -> prepare -> Gmail drafts/sends.

Usage:
  python run_daily.py --dry-run
  python run_daily.py --mode draft --limit 15
  python run_daily.py --mode send --limit 15
"""

from __future__ import annotations

import argparse
import csv
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import random
import subprocess
import sys
import time
from typing import Dict, List

from engine.digest_sender import send_daily_digest
from engine.gmail_engine import build_gmail_service, send_or_draft_email
from engine.resume_tailor import slugify
from scrapers.models import CSV_COLUMNS
from scrapers.storage import ensure_tracker_exists
from scrapers.text_utils import load_json_config


ROOT = Path(__file__).resolve().parent
TRACKER_CSV = ROOT / "data" / "jobs_tracker.csv"
DRAFTS_DIR = ROOT / "data" / "outreach_drafts"
CONFIG_DIR = ROOT / "config"


def _run_step(cmd: List[str], label: str) -> None:
    print(f"\n=== [{label}] {' '.join(cmd)} ===")
    proc = subprocess.run(cmd, cwd=str(ROOT), check=False)
    if proc.returncode != 0:
        print(f"[WARN] Step '{label}' exited with code {proc.returncode}")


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


def _find_draft_json(row: Dict[str, str], drafts_dir: Path) -> Path | None:
    job_id = row.get("job_id", "")
    expected = drafts_dir / f"{slugify(row.get('company', ''), 22)}_{slugify(row.get('title', ''), 26)}_{job_id}.json"
    if expected.exists():
        return expected
    matches = list(drafts_dir.glob(f"*_{job_id}.json"))
    return matches[0] if matches else None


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


def _is_intern_or_fresher(title: str) -> bool:
    t = (title or "").lower()
    return any(k in t for k in ("intern", "fresher", "new grad", "graduate", "trainee", "associate"))


def _recently_contacted_emails(rows: List[Dict[str, str]], days: int = 14) -> set[str]:
    """Return lowercased emails already drafted/sent within the last `days` days."""
    cutoff = datetime.now(timezone.utc) - timedelta(days=days)
    recent: set[str] = set()
    for row in rows:
        if row.get("status") not in {"SENT", "DRAFTED", "REPLIED"}:
            continue
        email = (row.get("contact_email") or "").strip().lower()
        sent_dt = _parse_iso(row.get("sent_at", ""))
        if email and sent_dt and sent_dt >= cutoff:
            recent.add(email)
    return recent


def main() -> int:
    parser = argparse.ArgumentParser(description="Daily 8:00 AM Job-Hunting Engine orchestrator")
    parser.add_argument("--mode", choices=["draft", "send"], default="draft", help="Gmail mode (default: draft)")
    parser.add_argument("--limit", type=int, default=15, help="Max emails/drafts per run (recommended 10-20)")
    parser.add_argument("--cooldown-days", type=int, default=14, help="Per-recipient-email cooldown in days (default: 14)")
    parser.add_argument("--dry-run", action="store_true", help="Run full pipeline without Gmail API calls or delays")
    parser.add_argument("--skip-ingest", action="store_true", help="Skip ingest.py --all")
    parser.add_argument("--send-digest", action="store_true", help="Send daily Apply Queue digest email to yourself")
    parser.add_argument("--tracker", type=Path, default=TRACKER_CSV)
    args = parser.parse_args()

    py = sys.executable
    if not args.skip_ingest and not args.dry_run:
        _run_step([py, "ingest.py", "--all"], "Stage 1: Ingest All")
    elif args.dry_run:
        print("[DRY-RUN] Skipping live network ingestion inside run_daily.py (run ingest.py separately).")

    _run_step([py, "match.py"], "Stage 2: Match JDs")
    _run_step([py, "prepare.py"], "Stage 3: Tailor + Compile PDF + Draft")

    rows = _load_rows(args.tracker)
    profile = load_json_config(CONFIG_DIR / "profile.json")
    _ = profile  # reserved for future logging

    recent_emails = _recently_contacted_emails(rows, days=args.cooldown_days)
    raw_eligible = [
        r for r in rows
        if r.get("status") == "READY_TO_SEND"
        and (r.get("contact_email") or "").strip()
        and (r.get("tailored_pdf_path") or "").strip()
        and Path(r["tailored_pdf_path"]).exists()
    ]
    # Prefer intern/fresher roles first, then highest match score.
    raw_eligible.sort(
        key=lambda r: (
            1 if _is_intern_or_fresher(r.get("title", "")) else 0,
            int(r.get("match_score") or 0),
        ),
        reverse=True,
    )

    eligible: List[Dict[str, str]] = []
    seen_emails: set[str] = set(recent_emails)
    skipped_cooldown = 0
    for r in raw_eligible:
        email_low = r["contact_email"].strip().lower()
        if email_low in seen_emails:
            skipped_cooldown += 1
            print(f"  [COOLDOWN-SKIP] {r.get('company')} — {r.get('title')} ({email_low} already targeted within {args.cooldown_days}d)")
            continue
        seen_emails.add(email_low)
        eligible.append(r)

    print(f"\n=== [Stage 5: Gmail Outreach ({args.mode}{', DRY-RUN' if args.dry_run else ''})] ===")
    print(
        f"[INFO] Eligible READY_TO_SEND rows after {args.cooldown_days}d per-recipient guard: "
        f"{len(eligible)} (skipped={skipped_cooldown}, limit={args.limit})"
    )
    processed = 0

    if not eligible:
        ready_no_email = sum(1 for r in rows if r.get("status") == "READY_TO_SEND" and not (r.get("contact_email") or "").strip())
        shortlisted_no_pdf = sum(1 for r in rows if r.get("status") == "SHORTLISTED")
        print(f"[INFO] Nothing to send yet. (READY_TO_SEND missing email: {ready_no_email} | SHORTLISTED without compiled PDF: {shortlisted_no_pdf})")
    else:
        service = None
        if not args.dry_run:
            try:
                service = build_gmail_service()
            except Exception as exc:
                print(f"[ERROR] Gmail auth failed: {exc}", file=sys.stderr)
                service = None

        if args.dry_run or service is not None:
            for row in eligible[: args.limit]:
                draft_json = _find_draft_json(row, DRAFTS_DIR)
                if not draft_json:
                    print(f"[SKIP] Missing structured draft JSON for [{row.get('job_id')}]")
                    continue

                payload = json.loads(draft_json.read_text(encoding="utf-8"))
                to_email = row["contact_email"].strip()
                subject = payload.get("subject", f"{row.get('title')} at {row.get('company')}")
                body = payload.get("body", "")
                pdf_path = Path(row["tailored_pdf_path"])

                if args.dry_run:
                    print(f"  [DRY-RUN] Would {args.mode} -> {to_email} | '{subject}' | attach={pdf_path.name}")
                    processed += 1
                    continue

                if processed > 0 and args.mode == "send":
                    delay = random.randint(120, 300)
                    print(f"[INFO] Sleeping {delay}s before next live send for deliverability...")
                    time.sleep(delay)

                try:
                    thread_id, msg_id = send_or_draft_email(
                        service=service,
                        to_email=to_email,
                        subject=subject,
                        body=body,
                        attachment_path=pdf_path,
                        mode=args.mode,
                    )
                    row["gmail_thread_id"] = thread_id
                    row["gmail_message_id"] = msg_id
                    row["sent_at"] = datetime.now(timezone.utc).isoformat(timespec="seconds")
                    row["followup_count"] = "0"
                    row["status"] = "SENT" if args.mode == "send" else "DRAFTED"
                    processed += 1
                    print(f"  [{'SENT' if args.mode == 'send' else 'DRAFTED'}] {row.get('company')} -> {to_email} (thread={thread_id})")
                except Exception as exc:
                    print(f"  [ERROR] Failed for [{row.get('job_id')}]: {exc}", file=sys.stderr)

    if not args.dry_run and processed > 0:
        _save_rows(args.tracker, rows)

    print(f"[DONE] Processed {processed} outreach item(s).")

    print("\n=== [Stage 6: Daily Apply Queue Digest] ===")
    if args.send_digest:
        try:
            send_daily_digest(
                csv_path=args.tracker,
                profile_path=CONFIG_DIR / "profile.json",
                limit=max(10, min(20, args.limit)),
                dry_run=args.dry_run,
            )
        except Exception as exc:
            print(f"[ERROR] Daily digest failed: {exc}", file=sys.stderr)
            return 1
    else:
        print("[INFO] Skipped (pass --send-digest to email yourself the Daily Apply Queue).")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

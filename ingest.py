"""Stage 1 CLI: Ingest jobs from RSS/public feeds, a pasted JD URL, or pasted JD text.

Examples:
  python ingest.py --feeds
  python ingest.py --url "https://example.com/jobs/123" --company "Acme" --title "Data Analyst Intern"
  python ingest.py --text-file jd.txt --company "Flipkart" --title "SDE Intern" --location "Bengaluru"
  python ingest.py --paste --company "Swiggy" --title "Associate Product Manager"
"""

from __future__ import annotations

import argparse
from pathlib import Path
import sys
from typing import List

from scrapers import (
    JobRecord,
    append_new_jobs,
    fetch_all_feeds,
    ingest_manual_text,
    ingest_manual_url,
)
from scrapers.india_sources import build_india_portal_links, fetch_india_ats_boards
from scrapers.text_utils import load_json_config


ROOT = Path(__file__).resolve().parent
CONFIG_DIR = ROOT / "config"
DATA_DIR = ROOT / "data"
TRACKER_CSV = DATA_DIR / "jobs_tracker.csv"


def _read_multiline_stdin() -> str:
    print("Paste the job description below. Press Ctrl+Z then Enter (Windows) or Ctrl+D (Unix) when done:")
    return sys.stdin.read()


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Stage 1: Local-first deterministic job ingestion into data/jobs_tracker.csv"
    )
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--feeds", action="store_true", help="Pull from enabled feeds in config/feeds.json")
    mode.add_argument("--india", action="store_true", help="Pull from India/remote ATS boards in config/startup_boards.json")
    mode.add_argument("--all", action="store_true", help="Run both --feeds and --india")
    mode.add_argument("--url", type=str, help="Fetch and ingest a single job description URL")
    mode.add_argument("--text-file", type=Path, help="Ingest pasted job description text from a file")
    mode.add_argument("--paste", action="store_true", help="Paste job description text interactively via stdin")

    parser.add_argument("--title", type=str, default=None, help="Optional role title override")
    parser.add_argument("--company", type=str, default=None, help="Optional company name override")
    parser.add_argument("--location", type=str, default="India", help="Location (default: India)")
    parser.add_argument("--notes", type=str, default="", help="Optional notes to store in the CSV")
    parser.add_argument(
        "--tracker",
        type=Path,
        default=TRACKER_CSV,
        help="Path to CSV tracker (default: data/jobs_tracker.csv)",
    )
    parser.add_argument("--timeout", type=int, default=15, help="HTTP timeout in seconds (default: 15)")
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    try:
        targets = load_json_config(CONFIG_DIR / "targets.json")
        blacklist = load_json_config(CONFIG_DIR / "blacklist.json")
        feeds_cfg = load_json_config(CONFIG_DIR / "feeds.json")
    except Exception as exc:
        print(f"[ERROR] Failed to load config files: {exc}", file=sys.stderr)
        return 1

    candidates: List[JobRecord] = []
    errors: List[str] = []

    try:
        if args.feeds or args.all:
            feed_recs, feed_errs = fetch_all_feeds(
                feeds_cfg=feeds_cfg,
                targets=targets,
                blacklist=blacklist,
                timeout=args.timeout,
            )
            candidates.extend(feed_recs)
            errors.extend(feed_errs)
            print(f"[INFO] Feeds returned {len(feed_recs)} candidate role(s).")

        if args.india or args.all:
            boards_path = CONFIG_DIR / "startup_boards.json"
            if boards_path.exists():
                boards_cfg = load_json_config(boards_path)
                ats_recs, ats_errs = fetch_india_ats_boards(
                    boards_cfg=boards_cfg,
                    targets=targets,
                    blacklist=blacklist,
                    timeout=args.timeout,
                )
                candidates.extend(ats_recs)
                errors.extend(ats_errs)
                print(f"[INFO] India/Startup ATS boards returned {len(ats_recs)} candidate role(s).")
            else:
                errors.append(f"Missing {boards_path}")

            print("[INFO] India portal search links (for manual paste / --url):")
            for item in build_india_portal_links():
                print(f"  - {item['portal']}: {item['url']}")

        if args.url:
            rec = ingest_manual_url(
                url=args.url,
                targets=targets,
                title=args.title,
                company=args.company,
                location=args.location,
                timeout=args.timeout,
                notes=args.notes,
            )
            candidates.append(rec)
        elif args.text_file:
            if not args.text_file.exists():
                print(f"[ERROR] File not found: {args.text_file}", file=sys.stderr)
                return 1
            raw_text = args.text_file.read_text(encoding="utf-8")
            rec = ingest_manual_text(
                text=raw_text,
                targets=targets,
                title=args.title,
                company=args.company,
                location=args.location,
                notes=args.notes,
            )
            candidates.append(rec)
        elif args.paste:
            raw_text = _read_multiline_stdin()
            rec = ingest_manual_text(
                text=raw_text,
                targets=targets,
                title=args.title,
                company=args.company,
                location=args.location,
                notes=args.notes,
            )
            candidates.append(rec)
    except Exception as exc:
        print(f"[ERROR] Ingestion failed: {exc}", file=sys.stderr)
        return 1

    added, skipped = append_new_jobs(args.tracker, candidates)

    print(f"[DONE] Added {len(added)} new job(s), skipped {skipped} duplicate(s) -> {args.tracker}")
    for job in added:
        print(f"  + [{job.job_id}] {job.company} — {job.title} ({job.role_track} | {job.location})")

    if errors:
        print("[WARN] Some feeds returned errors:")
        for err in errors:
            print(f"  ! {err}")

    return 0


if __name__ == "__main__":
    raise SystemExit(main())

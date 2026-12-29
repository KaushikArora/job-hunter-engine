"""Stage 2 CLI: Deterministically score jobs in data/jobs_tracker.csv.

Examples:
  python match.py
  python match.py --rescore
  python match.py --top 10
"""

from __future__ import annotations

import argparse
import csv
from pathlib import Path
import sys

from engine.jd_matcher import match_tracker_csv
from scrapers.text_utils import load_json_config


ROOT = Path(__file__).resolve().parent
CONFIG_DIR = ROOT / "config"
TRACKER_CSV = ROOT / "data" / "jobs_tracker.csv"


def _load_sorted_rows(csv_path: Path):
    with csv_path.open("r", newline="", encoding="utf-8") as fh:
        rows = list(csv.DictReader(fh))
    rows.sort(key=lambda r: int(r.get("match_score") or 0), reverse=True)
    return rows


def main() -> int:
    parser = argparse.ArgumentParser(description="Stage 2: Score jobs deterministically against profile.json")
    parser.add_argument("--tracker", type=Path, default=TRACKER_CSV, help="Path to jobs_tracker.csv")
    parser.add_argument("--rescore", action="store_true", help="Re-score all rows, including already scored ones")
    parser.add_argument("--top", type=int, default=5, help="Number of top jobs to display (default: 5)")
    args = parser.parse_args()

    try:
        profile = load_json_config(CONFIG_DIR / "profile.json")
        targets = load_json_config(CONFIG_DIR / "targets.json")
        updated = match_tracker_csv(args.tracker, profile, targets, rescore_all=args.rescore)
    except Exception as exc:
        print(f"[ERROR] Matching failed: {exc}", file=sys.stderr)
        return 1

    rows = _load_sorted_rows(args.tracker)
    shortlisted = sum(1 for r in rows if r.get("status") == "SHORTLISTED")
    review = sum(1 for r in rows if r.get("status") == "REVIEW")
    skip = sum(1 for r in rows if r.get("status") == "SKIP")

    print(f"[DONE] Scored {len(updated)} job(s). Totals -> SHORTLISTED: {shortlisted} | REVIEW: {review} | SKIP: {skip}")
    if not rows:
        return 0

    print(f"\nTop {min(args.top, len(rows))} Jobs:")
    print(f"{'ID':<13} {'Score':<6} {'Status':<12} {'Track':<17} {'Company':<22} Title")
    print("-" * 105)
    for row in rows[: args.top]:
        comp = (row.get("company") or "")[:20]
        title = (row.get("title") or "")[:40]
        print(
            f"{row.get('job_id',''):<13} {row.get('match_score',''):<6} "
            f"{row.get('status',''):<12} {row.get('recommended_track',''):<17} "
            f"{comp:<22} {title}"
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

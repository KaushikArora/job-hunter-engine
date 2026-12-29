"""Stage 3 CLI: Tailor LaTeX resume -> compile PDF -> draft outreach.

Marks a job READY_TO_SEND only when a job-specific tailored PDF (> 5 KB) exists.
Never attaches a generic resume.

Examples:
  python prepare.py
  python prepare.py --job-id ff8e05b5ba64
"""

from __future__ import annotations

import argparse
import csv
from pathlib import Path
import sys
from typing import Dict, List

from engine.outreach_drafter import draft_outreach
from engine.pdf_compiler import compile_tex_to_pdf
from engine.resume_tailor import tailor_resume
from scrapers.models import CSV_COLUMNS
from scrapers.storage import ensure_tracker_exists
from scrapers.text_utils import load_json_config


ROOT = Path(__file__).resolve().parent
CONFIG_DIR = ROOT / "config"
MASTER_TEX = ROOT / "master_resume.tex"
TRACKER_CSV = ROOT / "data" / "jobs_tracker.csv"
RESUMES_DIR = ROOT / "data" / "tailored_resumes"
DRAFTS_DIR = ROOT / "data" / "outreach_drafts"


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


def main() -> int:
    parser = argparse.ArgumentParser(
        description="Stage 3: Tailor master_resume.tex, compile PDF, and draft outreach"
    )
    parser.add_argument("--tracker", type=Path, default=TRACKER_CSV)
    parser.add_argument("--master-tex", type=Path, default=MASTER_TEX)
    parser.add_argument("--job-id", type=str, default=None, help="Prepare a specific job_id")
    parser.add_argument("--resumes-dir", type=Path, default=RESUMES_DIR)
    parser.add_argument("--drafts-dir", type=Path, default=DRAFTS_DIR)
    args = parser.parse_args()

    try:
        profile = load_json_config(CONFIG_DIR / "profile.json")
        rows = _load_rows(args.tracker)
    except Exception as exc:
        print(f"[ERROR] Failed to load inputs: {exc}", file=sys.stderr)
        return 1

    if args.job_id:
        targets = [r for r in rows if r.get("job_id") == args.job_id]
        if not targets:
            print(f"[ERROR] job_id not found in {args.tracker}: {args.job_id}", file=sys.stderr)
            return 1
    else:
        targets = [r for r in rows if r.get("status") == "SHORTLISTED"]

    if not targets:
        print("[INFO] No SHORTLISTED jobs to prepare yet. Run match.py or pass --job-id <id>.")
        return 0

    for row in targets:
        try:
            tex_path, notes_path = tailor_resume(row, args.master_tex, args.resumes_dir)
            pdf_path, pdf_msg = compile_tex_to_pdf(tex_path)
            if pdf_path:
                row["tailored_pdf_path"] = str(pdf_path)
                row["status"] = "READY_TO_SEND"
            elif "PAGE_OVERFLOW" in pdf_msg:
                row["tailored_pdf_path"] = ""
                row["status"] = "PAGE_OVERFLOW"
            else:
                row["tailored_pdf_path"] = ""
            draft_path = draft_outreach(row, profile, args.drafts_dir)

            print(f"[DONE] Prepared [{row.get('job_id')}] {row.get('company')} — {row.get('title')}")
            print(f"  tex   : {tex_path}")
            print(f"  pdf   : {pdf_path or 'NOT COMPILED'} ({pdf_msg})")
            print(f"  notes : {notes_path}")
            print(f"  draft : {draft_path}")
            print(f"  status: {row.get('status')}")
        except Exception as exc:
            print(f"[ERROR] Failed to prepare {row.get('job_id')}: {exc}", file=sys.stderr)
            return 1

    _save_rows(args.tracker, rows)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

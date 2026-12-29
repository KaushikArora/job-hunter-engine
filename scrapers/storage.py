"""Deterministic CSV storage and deduplication for data/jobs_tracker.csv."""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Iterable, List, Set, Tuple

from .models import CSV_COLUMNS, JobRecord


def _migrate_csv_if_needed(csv_path: Path) -> None:
    """Upgrade an older tracker CSV header to CSV_COLUMNS without losing rows."""
    if not csv_path.exists() or csv_path.stat().st_size == 0:
        return
    with csv_path.open("r", newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        existing_header = reader.fieldnames or []
        if existing_header == CSV_COLUMNS:
            return
        rows = [dict(r) for r in reader]

    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        for row in rows:
            writer.writerow({col: str(row.get(col, "")) for col in CSV_COLUMNS})


def ensure_tracker_exists(csv_path: Path) -> None:
    """Create parent directories and header row if tracker does not exist."""
    csv_path.parent.mkdir(parents=True, exist_ok=True)
    if not csv_path.exists() or csv_path.stat().st_size == 0:
        with csv_path.open("w", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=CSV_COLUMNS)
            writer.writeheader()
    else:
        _migrate_csv_if_needed(csv_path)


def load_existing_keys(csv_path: Path) -> Set[str]:
    """Load dedup_key and job_id values already saved in jobs_tracker.csv."""
    ensure_tracker_exists(csv_path)
    keys: Set[str] = set()
    with csv_path.open("r", newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        for row in reader:
            if row.get("dedup_key"):
                keys.add(row["dedup_key"].strip())
            if row.get("job_id"):
                keys.add(row["job_id"].strip())
    return keys


def append_new_jobs(csv_path: Path, jobs: Iterable[JobRecord]) -> Tuple[List[JobRecord], int]:
    """Append only jobs not already present in csv_path. Returns (added, skipped_count)."""
    existing = load_existing_keys(csv_path)
    added: List[JobRecord] = []
    skipped = 0

    for job in jobs:
        if job.dedup_key in existing or job.job_id in existing:
            skipped += 1
            continue
        existing.add(job.dedup_key)
        existing.add(job.job_id)
        added.append(job)

    if added:
        with csv_path.open("a", newline="", encoding="utf-8") as fh:
            writer = csv.DictWriter(fh, fieldnames=CSV_COLUMNS)
            for job in added:
                writer.writerow(job.to_row())

    return added, skipped

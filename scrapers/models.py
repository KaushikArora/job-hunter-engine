"""Standardized data model and deterministic hashing for ingested jobs."""

from __future__ import annotations

from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
import hashlib
import re
from typing import Dict, List


CSV_COLUMNS: List[str] = [
    "job_id",
    "title",
    "company",
    "location",
    "role_track",
    "source",
    "url",
    "posted_date",
    "ingested_at",
    "match_score",
    "recommended_track",
    "top_projects",
    "missing_keywords",
    "status",
    "contact_name",
    "contact_email",
    "tailored_pdf_path",
    "gmail_thread_id",
    "gmail_message_id",
    "sent_at",
    "followup_count",
    "followup_sent_at",
    "dedup_key",
    "notes",
    "description",
]


def _normalize_token(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", " ", (value or "").lower()).strip()


def make_dedup_key(company: str, title: str, url: str = "") -> str:
    """Deterministic key used to deduplicate jobs across sources."""
    norm_url = (url or "").strip().lower().split("?")[0].rstrip("/")
    if norm_url:
        return f"url:{hashlib.sha256(norm_url.encode('utf-8')).hexdigest()[:16]}"
    norm_ct = f"{_normalize_token(company)}|{_normalize_token(title)}"
    return f"ct:{hashlib.sha256(norm_ct.encode('utf-8')).hexdigest()[:16]}"


def make_job_id(company: str, title: str, url: str = "") -> str:
    """Short deterministic 12-char ID for human-readable tracking."""
    seed = f"{_normalize_token(company)}|{_normalize_token(title)}|{(url or '').strip().lower()}"
    return hashlib.sha1(seed.encode("utf-8")).hexdigest()[:12]


@dataclass
class JobRecord:
    title: str
    company: str
    description: str
    location: str = "Unknown"
    role_track: str = "Unclassified"
    source: str = "manual"
    url: str = ""
    posted_date: str = ""
    ingested_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat(timespec="seconds")
    )
    match_score: str = ""
    recommended_track: str = ""
    top_projects: str = ""
    missing_keywords: str = ""
    status: str = "new"
    contact_name: str = ""
    contact_email: str = ""
    tailored_pdf_path: str = ""
    gmail_thread_id: str = ""
    gmail_message_id: str = ""
    sent_at: str = ""
    followup_count: str = "0"
    followup_sent_at: str = ""
    notes: str = ""
    job_id: str = ""
    dedup_key: str = ""

    def __post_init__(self) -> None:
        self.title = " ".join((self.title or "").split())
        self.company = " ".join((self.company or "").split()) or "Unknown Company"
        self.location = " ".join((self.location or "").split()) or "Unknown"
        self.url = (self.url or "").strip()
        self.description = (self.description or "").strip()
        if not self.job_id:
            self.job_id = make_job_id(self.company, self.title, self.url)
        if not self.dedup_key:
            self.dedup_key = make_dedup_key(self.company, self.title, self.url)

    def to_row(self) -> Dict[str, str]:
        data = asdict(self)
        return {col: str(data.get(col, "")) for col in CSV_COLUMNS}

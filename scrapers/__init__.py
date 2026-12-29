"""Modular job fetchers that emit standardized JobRecord objects."""

from .models import CSV_COLUMNS, JobRecord
from .feed_fetcher import fetch_all_feeds
from .manual_parser import ingest_manual_text, ingest_manual_url
from .storage import append_new_jobs, load_existing_keys

__all__ = [
    "CSV_COLUMNS",
    "JobRecord",
    "append_new_jobs",
    "fetch_all_feeds",
    "ingest_manual_text",
    "ingest_manual_url",
    "load_existing_keys",
]

"""Deterministic fetchers for RSS feeds and public JSON job APIs."""

from __future__ import annotations

from typing import Dict, List, Tuple

from .models import JobRecord
from .text_utils import classify_role, passes_filters, strip_html


_HEADERS = {"User-Agent": "JobHunterEngine/1.0 (+local-first pipeline)"}


def _split_rss_title(raw_title: str) -> Tuple[str, str]:
    """WeWorkRemotely-style titles often look like 'Company: Role Title'."""
    if ":" in raw_title:
        left, right = raw_title.split(":", 1)
        return left.strip(), right.strip()
    return "Unknown Company", raw_title.strip()


def fetch_rss_feed(feed_cfg: Dict, targets: Dict, blacklist: Dict, timeout: int = 15) -> List[JobRecord]:
    try:
        import feedparser
        import requests
    except ImportError as exc:
        raise RuntimeError(
            "Packages 'requests' and 'feedparser' are required for RSS feeds. Run: pip install -r requirements.txt"
        ) from exc

    resp = requests.get(feed_cfg["url"], headers=_HEADERS, timeout=timeout)
    resp.raise_for_status()
    parsed = feedparser.parse(resp.content)

    records: List[JobRecord] = []
    for entry in parsed.entries:
        raw_title = entry.get("title", "")
        company, title = _split_rss_title(raw_title)
        description = strip_html(entry.get("summary", "") or entry.get("description", ""))
        location = entry.get("region", "") or "Remote"
        url = entry.get("link", "")
        posted = entry.get("published", "")

        keep, _ = passes_filters(
            title=title,
            company=company,
            location=location,
            description=description,
            targets=targets,
            blacklist=blacklist,
            strict_location=True,
            strict_seniority=True,
        )
        if not keep:
            continue

        records.append(
            JobRecord(
                title=title,
                company=company,
                location=location,
                role_track=classify_role(title, description, targets),
                source=f"rss:{feed_cfg['name']}",
                url=url,
                posted_date=posted,
                description=description[:15000],
            )
        )
    return records


def fetch_remotive_json(
    feed_cfg: Dict, targets: Dict, blacklist: Dict, timeout: int = 15
) -> List[JobRecord]:
    try:
        import requests
    except ImportError as exc:
        raise RuntimeError(
            "The 'requests' package is required for JSON API feeds. Run: pip install -r requirements.txt"
        ) from exc

    resp = requests.get(feed_cfg["url"], headers=_HEADERS, timeout=timeout)
    resp.raise_for_status()
    payload = resp.json()

    records: List[JobRecord] = []
    for item in payload.get("jobs", []):
        title = item.get("title", "")
        company = item.get("company_name", "")
        location = item.get("candidate_required_location", "") or "Remote"
        description = strip_html(item.get("description", ""))
        url = item.get("url", "")
        posted = item.get("publication_date", "")

        keep, _ = passes_filters(
            title=title,
            company=company,
            location=location,
            description=description,
            targets=targets,
            blacklist=blacklist,
            strict_location=True,
            strict_seniority=True,
        )
        if not keep:
            continue

        records.append(
            JobRecord(
                title=title,
                company=company,
                location=location,
                role_track=classify_role(title, description, targets),
                source=f"api:{feed_cfg['name']}",
                url=url,
                posted_date=posted,
                description=description[:15000],
            )
        )
    return records


def fetch_all_feeds(
    feeds_cfg: Dict, targets: Dict, blacklist: Dict, timeout: int = 15
) -> Tuple[List[JobRecord], List[str]]:
    """Fetch every enabled feed; return (records, error_messages)."""
    all_records: List[JobRecord] = []
    errors: List[str] = []

    for feed in feeds_cfg.get("feeds", []):
        if not feed.get("enabled", True):
            continue
        feed_type = feed.get("type", "rss")
        name = feed.get("name", feed.get("url", "unnamed"))
        try:
            if feed_type == "rss":
                all_records.extend(fetch_rss_feed(feed, targets, blacklist, timeout=timeout))
            elif feed_type == "remotive_json":
                all_records.extend(fetch_remotive_json(feed, targets, blacklist, timeout=timeout))
            else:
                errors.append(f"[{name}] Unsupported feed type: {feed_type}")
        except Exception as exc:
            errors.append(f"[{name}] Failed: {exc}")

    return all_records, errors

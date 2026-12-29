"""Broad India fresher/intern job sourcing: Greenhouse, Lever, Ashby + portal query URLs."""

from __future__ import annotations

from typing import Dict, List, Tuple
from urllib.parse import quote_plus

import requests

from .models import JobRecord
from .text_utils import classify_role, passes_filters, strip_html


_HEADERS = {"User-Agent": "JobHunterEngine/1.0 (+local-first India fresher pipeline)"}


def fetch_greenhouse_board(board: Dict, targets: Dict, blacklist: Dict, timeout: int = 12) -> List[JobRecord]:
    slug = board["slug"]
    company = board["company"]
    url = f"https://boards-api.greenhouse.io/v1/boards/{slug}/jobs?content=true"
    resp = requests.get(url, headers=_HEADERS, timeout=timeout)
    resp.raise_for_status()
    data = resp.json()

    records: List[JobRecord] = []
    for job in data.get("jobs", []):
        title = job.get("title", "")
        location = (job.get("location") or {}).get("name", "") or "Remote"
        description = strip_html(job.get("content", ""))
        job_url = job.get("absolute_url", "")
        posted = job.get("updated_at", "")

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
                source=f"greenhouse:{slug}",
                url=job_url,
                posted_date=posted,
                description=description[:15000],
            )
        )
    return records


def fetch_lever_board(board: Dict, targets: Dict, blacklist: Dict, timeout: int = 30) -> List[JobRecord]:
    slug = board["slug"]
    company = board["company"]
    url = f"https://api.lever.co/v0/postings/{slug}?mode=json"
    lever_timeout = max(timeout, 30)
    last_exc: Exception | None = None
    resp = None
    for attempt in range(2):
        try:
            resp = requests.get(url, headers=_HEADERS, timeout=lever_timeout)
            resp.raise_for_status()
            break
        except Exception as exc:
            last_exc = exc
            if attempt == 0:
                continue
            raise last_exc
    if resp is None:
        return []
    postings = resp.json()
    if not isinstance(postings, list):
        return []

    records: List[JobRecord] = []
    for job in postings:
        title = job.get("text", "")
        cats = job.get("categories") or {}
        location = cats.get("location", "") or "Remote"
        desc_parts = [
            job.get("descriptionPlain", ""),
            job.get("additionalPlain", ""),
        ]
        description = strip_html("\n".join(p for p in desc_parts if p))
        job_url = job.get("hostedUrl", "")
        posted = str(job.get("createdAt", ""))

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
                source=f"lever:{slug}",
                url=job_url,
                posted_date=posted,
                description=description[:15000],
            )
        )
    return records


def fetch_ashby_board(board: Dict, targets: Dict, blacklist: Dict, timeout: int = 12) -> List[JobRecord]:
    slug = board["slug"]
    company = board["company"]
    url = f"https://api.ashbyhq.com/posting-api/job-board/{slug}"
    resp = requests.get(url, headers=_HEADERS, timeout=timeout)
    resp.raise_for_status()
    data = resp.json()

    records: List[JobRecord] = []
    for job in data.get("jobs", []):
        title = job.get("title", "")
        location = job.get("location", "") or "Remote"
        description = strip_html(job.get("descriptionPlain", "") or job.get("descriptionHtml", ""))
        job_url = job.get("jobUrl", "")
        posted = job.get("publishedAt", "")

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
                source=f"ashby:{slug}",
                url=job_url,
                posted_date=posted,
                description=description[:15000],
            )
        )
    return records


def fetch_india_ats_boards(
    boards_cfg: Dict,
    targets: Dict,
    blacklist: Dict,
    timeout: int = 12,
) -> Tuple[List[JobRecord], List[str]]:
    """Fetch every enabled Greenhouse/Lever/Ashby board; return (records, warnings)."""
    all_records: List[JobRecord] = []
    errors: List[str] = []

    for board in boards_cfg.get("boards", []):
        if not board.get("enabled", True):
            continue
        ats = (board.get("ats") or "").lower()
        name = board.get("company", board.get("slug", "unknown"))
        try:
            if ats == "greenhouse":
                all_records.extend(fetch_greenhouse_board(board, targets, blacklist, timeout=timeout))
            elif ats == "lever":
                all_records.extend(fetch_lever_board(board, targets, blacklist, timeout=timeout))
            elif ats == "ashby":
                all_records.extend(fetch_ashby_board(board, targets, blacklist, timeout=timeout))
            else:
                errors.append(f"[{name}] Unsupported ATS type: {ats}")
        except Exception as exc:
            errors.append(f"[{name}/{ats}] {exc}")

    return all_records, errors


def build_india_portal_links(role_query: str = "SDE Data Analyst Intern") -> List[Dict[str, str]]:
    """Generate direct search URLs for major India fresher portals (zero scraping TOS violation)."""
    q = quote_plus(role_query)
    return [
        {
            "portal": "LinkedIn (Past 24h, Entry Level, India)",
            "url": f"https://www.linkedin.com/jobs/search/?keywords={q}&location=India&f_TPR=r86400&f_E=1%2C2",
        },
        {
            "portal": "YC Work at a Startup",
            "url": f"https://www.workatastartup.com/jobs?query={q}&remote=yes",
        },
        {
            "portal": "Wellfound (India)",
            "url": f"https://wellfound.com/jobs?query={q}&location=India",
        },
        {
            "portal": "Instahyre",
            "url": "https://www.instahyre.com/search-jobs/",
        },
        {
            "portal": "Cutshort",
            "url": "https://cutshort.io/jobs",
        },
        {
            "portal": "Hirist",
            "url": f"https://www.hirist.tech/k/{q.replace('+', '-')}-jobs.html",
        },
        {
            "portal": "Cuvette",
            "url": "https://cuvette.tech/app/student/jobs/fulltimeJobs",
        },
        {
            "portal": "Unstop",
            "url": f"https://unstop.com/jobs?searchTerm={q}",
        },
        {
            "portal": "Internshala",
            "url": f"https://internshala.com/internships/keywords-{q}/",
        },
    ]

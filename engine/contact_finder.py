"""Stage 6: Recruiter Contact Finder & Enrichment Engine.

For SHORTLISTED / READY_TO_SEND jobs missing contact_email:
  1. Scans scraped JD text for explicit hiring emails (careers@, jobs@, hiring@, etc.).
  2. Optionally queries Hunter.io Domain Search API if HUNTER_API_KEY is set.
  3. Generates data/find_contacts_today.md with 1-click LinkedIn People search links.
  4. Provides set_contact() and bulk_import_contacts() helpers for enrich.py.
"""

from __future__ import annotations

import csv
import os
from pathlib import Path
import re
from typing import Dict, List, Optional, Tuple
from urllib.parse import quote_plus, urlparse

import requests

from scrapers.models import CSV_COLUMNS
from scrapers.storage import ensure_tracker_exists


_EMAIL_RE = re.compile(r"\b[a-zA-Z0-9._%+\-]+@[a-zA-Z0-9.\-]+\.[a-zA-Z]{2,}\b")
_GENERIC_ATS_HOSTS = (
    "greenhouse.io",
    "lever.co",
    "ashbyhq.com",
    "workday.com",
    "myworkdayjobs.com",
    "linkedin.com",
    "remotive.com",
    "weworkremotely.com",
    "wellfound.com",
    "instahyre.com",
    "unstop.com",
    "internshala.com",
    "smartrecruiters.com",
    "bamboohr.com",
)
_PREFERRED_PREFIXES = ("talent", "recruit", "hiring", "careers", "jobs", "hr", "people")
_IGNORED_SUBSTRINGS = ("noreply", "no-reply", "donotreply", "example.com", "sentry.io", "privacy@", "legal@", "security@")


def _clean_company_domain(company: str, url: str) -> str:
    """Return likely corporate domain, skipping generic ATS hosting domains."""
    if url:
        netloc = urlparse(url).netloc.lower()
        netloc = re.sub(r"^www\.", "", netloc)
        if netloc and not any(host in netloc for host in _GENERIC_ATS_HOSTS):
            return netloc
    # Fallback heuristic: strip spaces/punctuation and assume .com
    slug = re.sub(r"[^a-z0-9]+", "", (company or "").lower())
    if slug:
        return f"{slug}.com"
    return ""


def extract_email_from_jd(description: str) -> Optional[str]:
    """Return the highest-priority hiring email found inside JD text, if any."""
    if not description:
        return None
    matches = _EMAIL_RE.findall(description)
    filtered = [
        m.lower()
        for m in matches
        if not any(bad in m.lower() for bad in _IGNORED_SUBSTRINGS)
    ]
    if not filtered:
        return None
    # Prefer hiring/careers/talent/recruiting prefixes first
    for prefix in _PREFERRED_PREFIXES:
        for email in filtered:
            if email.startswith(prefix):
                return email
    return filtered[0]


def lookup_hunter_contact(domain: str, api_key: str, timeout: int = 12) -> Tuple[str, str]:
    """Query Hunter.io Domain Search API for a verified HR/Talent/Engineering contact.

    Returns (full_name, email) or ("", "").
    """
    if not domain or not api_key:
        return "", ""
    url = "https://api.hunter.io/v2/domain-search"
    params = {
        "domain": domain,
        "api_key": api_key,
        "limit": 10,
    }
    resp = requests.get(url, params=params, timeout=timeout)
    if resp.status_code != 200:
        return "", ""
    data = resp.json().get("data", {})
    emails = data.get("emails", [])
    if not emails:
        return "", ""

    # Rank HR/Talent/Recruiting/People/Engineering contacts highest
    def _rank(item: Dict) -> int:
        pos = (item.get("position") or "").lower()
        dept = (item.get("department") or "").lower()
        blob = f"{pos} {dept}"
        if any(k in blob for k in ("talent", "recruit", "hiring", "hr", "people")):
            return 3
        if any(k in blob for k in ("engineering manager", "head of engineering", "vp engineering", "product")):
            return 2
        if item.get("verification", {}).get("status") == "valid":
            return 1
        return 0

    emails_sorted = sorted(emails, key=_rank, reverse=True)
    best = emails_sorted[0]
    email = (best.get("value") or "").strip()
    first = (best.get("first_name") or "").strip()
    last = (best.get("last_name") or "").strip()
    full_name = f"{first} {last}".strip()
    return full_name, email


def linkedin_people_search_url(company: str) -> str:
    query = f'"{company}" ("Recruiter" OR "Talent Acquisition" OR "Engineering Manager") India'
    return f"https://www.linkedin.com/search/results/people/?keywords={quote_plus(query)}"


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


def run_contact_discovery(
    csv_path: Path,
    queue_md_path: Path,
) -> Dict[str, int]:
    """Enrich missing emails for SHORTLISTED / READY_TO_SEND jobs and write find_contacts_today.md."""
    rows = _load_rows(csv_path)
    hunter_key = os.environ.get("HUNTER_API_KEY", "").strip()

    found_jd = 0
    found_hunter = 0
    queued: List[Dict[str, str]] = []
    hunter_cache: Dict[str, Tuple[str, str]] = {}

    for row in rows:
        if row.get("status") not in {"SHORTLISTED", "READY_TO_SEND"}:
            continue
        if (row.get("contact_email") or "").strip():
            continue

        company = row.get("company", "").strip()
        url = row.get("url", "").strip()
        desc = row.get("description", "")
        domain = _clean_company_domain(company, url)

        # 1) Explicit email inside scraped JD text
        jd_email = extract_email_from_jd(desc)
        if jd_email:
            row["contact_email"] = jd_email
            if not row.get("contact_name"):
                row["contact_name"] = ""
            found_jd += 1
            continue

        # 2) Optional Hunter.io lookup (cached per company domain)
        if hunter_key and domain:
            if domain not in hunter_cache:
                try:
                    hunter_cache[domain] = lookup_hunter_contact(domain, hunter_key)
                except Exception:
                    hunter_cache[domain] = ("", "")
            h_name, h_email = hunter_cache[domain]
            if h_email:
                row["contact_name"] = h_name
                row["contact_email"] = h_email
                found_hunter += 1
                continue

        # 3) Otherwise queue for 1-click LinkedIn People lookup
        queued.append({
            "job_id": row.get("job_id", ""),
            "company": company,
            "title": row.get("title", ""),
            "location": row.get("location", ""),
            "match_score": row.get("match_score", ""),
            "status": row.get("status", ""),
            "domain": domain,
            "search_url": linkedin_people_search_url(company),
        })

    _save_rows(csv_path, rows)

    queue_md_path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "# Find Contacts Today",
        "",
        f"- **Auto-found from JD text:** {found_jd}",
        f"- **Auto-found from Hunter.io:** {found_hunter}" + (" (HUNTER_API_KEY not set)" if not hunter_key else ""),
        f"- **Queued for LinkedIn lookup:** {len(queued)}",
        "",
        "Click a LinkedIn search link, grab the recruiter/hiring manager's name & email, and run the command shown:",
        "",
    ]

    if not queued:
        lines.append("All shortlisted/ready jobs already have a `contact_email`.")
    else:
        for item in queued:
            lines.extend([
                f"### {item['company']} — {item['title']} (`{item['job_id']}` | Score {item['match_score']} | {item['location']})",
                f"- **LinkedIn Search:** [Open People Search]({item['search_url']})",
                f"- **Likely Domain:** `{item['domain']}`",
                f"- **Save Contact:** `python enrich.py --set {item['job_id']} --name \"First Last\" --email \"first@{item['domain']}\"`",
                "",
            ])

    queue_md_path.write_text("\n".join(lines), encoding="utf-8")
    return {
        "found_jd": found_jd,
        "found_hunter": found_hunter,
        "queued": len(queued),
    }


def set_contact(csv_path: Path, job_id: str, name: str, email: str) -> bool:
    """Update contact_name and contact_email for a single job_id."""
    rows = _load_rows(csv_path)
    updated = False
    for row in rows:
        if row.get("job_id") == job_id:
            row["contact_name"] = name.strip()
            row["contact_email"] = email.strip()
            updated = True
            break
    if updated:
        _save_rows(csv_path, rows)
    return updated


def bulk_import_contacts(tracker_csv: Path, contacts_csv: Path) -> Tuple[int, int]:
    """Import contact_name/contact_email rows keyed by job_id from a CSV file."""
    if not contacts_csv.exists():
        raise FileNotFoundError(f"Contacts CSV not found: {contacts_csv}")

    rows = _load_rows(tracker_csv)
    by_id = {r.get("job_id", ""): r for r in rows}

    matched = 0
    missed = 0
    with contacts_csv.open("r", newline="", encoding="utf-8") as fh:
        for item in csv.DictReader(fh):
            jid = (item.get("job_id") or "").strip()
            email = (item.get("email") or item.get("contact_email") or "").strip()
            name = (item.get("name") or item.get("contact_name") or "").strip()
            if jid in by_id and email:
                by_id[jid]["contact_name"] = name
                by_id[jid]["contact_email"] = email
                matched += 1
            else:
                missed += 1

    if matched:
        _save_rows(tracker_csv, rows)
    return matched, missed

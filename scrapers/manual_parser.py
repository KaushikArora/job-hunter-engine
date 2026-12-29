"""Manual JD ingestion from pasted text or a single URL."""

from __future__ import annotations

import re
from typing import Dict, Optional
from urllib.parse import urlparse

from .models import JobRecord
from .text_utils import classify_role, strip_html


_DEFAULT_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    ),
    "Accept-Language": "en-US,en;q=0.9",
}


def _extract_title_from_html(html: str) -> str:
    match = re.search(r"(?is)<title[^>]*>(.*?)</title>", html)
    if not match:
        return ""
    title = strip_html(match.group(1))
    return title.split("|")[0].split("–")[0].split("-")[0].strip()


def _infer_company_from_url(url: str) -> str:
    netloc = urlparse(url).netloc.lower()
    netloc = re.sub(r"^www\.", "", netloc)
    return netloc.split(".")[0].title() if netloc else "Unknown Company"


def ingest_manual_text(
    text: str,
    targets: Dict,
    title: Optional[str] = None,
    company: Optional[str] = None,
    location: str = "India",
    url: str = "",
    notes: str = "",
) -> JobRecord:
    """Turn pasted JD text into a standardized JobRecord."""
    cleaned = strip_html(text)
    if not cleaned:
        raise ValueError("Pasted job description text is empty.")

    lines = [line.strip() for line in cleaned.splitlines() if line.strip()]
    resolved_title = (title or "").strip() or (lines[0][:120] if lines else "Untitled Role")
    resolved_company = (company or "").strip() or (
        _infer_company_from_url(url) if url else "Unknown Company"
    )
    track = classify_role(resolved_title, cleaned, targets)

    return JobRecord(
        title=resolved_title,
        company=resolved_company,
        location=location or "India",
        role_track=track,
        source="manual_text",
        url=url,
        description=cleaned,
        notes=notes,
    )


def ingest_manual_url(
    url: str,
    targets: Dict,
    title: Optional[str] = None,
    company: Optional[str] = None,
    location: str = "India",
    timeout: int = 15,
    notes: str = "",
) -> JobRecord:
    """Fetch a public JD URL and extract plain text cleanly."""
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        raise ValueError(f"Invalid URL: {url}")

    try:
        import requests
    except ImportError as exc:
        raise RuntimeError(
            "The 'requests' package is required for --url ingestion. Run: pip install -r requirements.txt"
        ) from exc

    resp = requests.get(url, headers=_DEFAULT_HEADERS, timeout=timeout)
    resp.raise_for_status()
    raw_html = resp.text

    extracted_title = (title or "").strip() or _extract_title_from_html(raw_html) or "Untitled Role"
    extracted_company = (company or "").strip() or _infer_company_from_url(url)
    text = strip_html(raw_html)
    track = classify_role(extracted_title, text, targets)

    return JobRecord(
        title=extracted_title,
        company=extracted_company,
        location=location or "India",
        role_track=track,
        source="manual_url",
        url=url,
        description=text[:15000],
        notes=notes,
    )

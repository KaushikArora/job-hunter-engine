"""Deterministic text cleaning, role classification, and blacklist filtering."""

from __future__ import annotations

from html import unescape
import json
from pathlib import Path
import re
from typing import Dict, List, Tuple


_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")


def strip_html(raw: str) -> str:
    """Convert HTML snippet to clean plain text."""
    if not raw:
        return ""
    text = re.sub(r"(?is)<(script|style).*?>.*?</\1>", " ", raw)
    text = re.sub(r"(?i)<br\s*/?>|</p>|</li>|</div>", "\n", text)
    text = _TAG_RE.sub(" ", text)
    text = unescape(text)
    lines = [" ".join(line.split()) for line in text.splitlines()]
    return "\n".join(line for line in lines if line)


def collapse_ws(text: str) -> str:
    return _WS_RE.sub(" ", text or "").strip()


def load_json_config(path: Path) -> Dict:
    with path.open("r", encoding="utf-8") as fh:
        return json.load(fh)


def classify_role(title: str, description: str, targets: Dict) -> str:
    """Return matching role track from config/targets.json, or 'Other'."""
    haystack = f"{title} {description[:500]}".lower()
    title_low = (title or "").lower()
    roles_map: Dict[str, List[str]] = targets.get("roles", {})

    # Prefer matches in the title first for higher precision.
    for track, keywords in roles_map.items():
        if any(kw.lower() in title_low for kw in keywords):
            return track

    for track, keywords in roles_map.items():
        if any(kw.lower() in haystack for kw in keywords):
            return track

    return "Other"


def passes_filters(
    title: str,
    company: str,
    location: str,
    description: str,
    targets: Dict,
    blacklist: Dict,
    strict_location: bool = True,
    strict_seniority: bool = True,
) -> Tuple[bool, str]:
    """Deterministic filter returning (keep, reason)."""
    comp_low = (company or "").lower()
    title_low = (title or "").lower()
    loc_low = (location or "").lower()
    blob_low = f"{title_low} {description[:1500].lower()}"

    for bad_comp in blacklist.get("blacklisted_companies", []):
        if bad_comp and bad_comp.lower() in comp_low:
            return False, f"blacklisted company: {bad_comp}"

    for bad_kw in blacklist.get("blacklisted_keywords", []):
        if bad_kw and bad_kw.lower() in blob_low:
            return False, f"blacklisted keyword: {bad_kw}"

    if strict_seniority:
        for exc in targets.get("seniority_exclude", []):
            if exc.lower() in title_low:
                return False, f"excluded seniority in title: {exc}"

    if strict_location:
        locs = [loc.lower() for loc in targets.get("locations_india", [])]
        if locs and not any(loc in loc_low or loc in blob_low[:400] for loc in locs):
            return False, f"location outside target list: {location}"

    track = classify_role(title, description, targets)
    if track == "Other":
        return False, "does not match target roles"

    return True, f"matched track: {track}"

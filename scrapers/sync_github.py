"""Stage 4: Sync public GitHub repositories into config/profile.json and master_resume.tex.

Usage:
  python scrapers/sync_github.py
  python scrapers/sync_github.py --username KaushikArora
"""

from __future__ import annotations

import argparse
import base64
import json
import os
from pathlib import Path
import re
import sys
from typing import Dict, List, Set

import requests


ROOT = Path(__file__).resolve().parent.parent
PROFILE_PATH = ROOT / "config" / "profile.json"
MASTER_TEX_PATH = ROOT / "master_resume.tex"
GITHUB_API = "https://api.github.com"

# Normalized substrings of existing curated projects so we never duplicate them.
_EXISTING_ALIASES: Set[str] = {
    "pulseai",
    "nexus",
    "user_management_system",
    "usermanagementsystem",
    "finsight",
    "d2c data pipeline",
    "d2c-data-pipeline",
    "d2c-data-nl2sql-hub",
    "d2cdatanl2sqlhub",
    "nl-to-sql",
    "campaign content ops",
    "campaign-content-ops",
    "disaster management",
    "disaster-management",
    "internship management",
    "internship-management",
}


def _norm(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (text or "").lower())


def latex_escape(text: str) -> str:
    """Escape special LaTeX characters cleanly for Overleaf-safe output."""
    replacements = [
        ("\\", r"\textbackslash{}"),
        ("&", r"\&"),
        ("%", r"\%"),
        ("$", r"\$"),
        ("#", r"\#"),
        ("_", r"\_"),
        ("{", r"\{"),
        ("}", r"\}"),
        ("~", r"\textasciitilde{}"),
        ("^", r"\textasciicircum{}"),
    ]
    out = text or ""
    for src, dst in replacements:
        out = out.replace(src, dst)
    return " ".join(out.split())


def _github_headers() -> Dict[str, str]:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "JobHunterEngine/1.0",
    }
    token = os.environ.get("GITHUB_TOKEN", "").strip()
    if token:
        headers["Authorization"] = f"Bearer {token}"
    return headers


def fetch_repos(username: str, timeout: int = 20) -> List[Dict]:
    repos: List[Dict] = []
    page = 1
    headers = _github_headers()
    while True:
        url = f"{GITHUB_API}/users/{username}/repos?type=public&sort=updated&per_page=100&page={page}"
        resp = requests.get(url, headers=headers, timeout=timeout)
        resp.raise_for_status()
        batch = resp.json()
        if not batch:
            break
        repos.extend(r for r in batch if not r.get("fork", False))
        if len(batch) < 100:
            break
        page += 1
    return repos


def fetch_readme_excerpt(username: str, repo_name: str, max_chars: int = 1500, timeout: int = 15) -> str:
    url = f"{GITHUB_API}/repos/{username}/{repo_name}/readme"
    resp = requests.get(url, headers=_github_headers(), timeout=timeout)
    if resp.status_code != 200:
        return ""
    data = resp.json()
    content = data.get("content", "")
    if not content:
        return ""
    try:
        decoded = base64.b64decode(content).decode("utf-8", errors="ignore")
    except Exception:
        return ""
    # Strip markdown image/badge lines and collapse whitespace for cleaner summaries
    cleaned_lines: List[str] = []
    for line in decoded.splitlines():
        s = line.strip()
        if not s or s.startswith("![") or s.startswith("[![") or s.startswith("```"):
            continue
        s = re.sub(r"^#+\s*", "", s)
        cleaned_lines.append(s)
    return "\n".join(cleaned_lines)[:max_chars].strip()


def infer_tracks(lang: str, topics: List[str], desc: str, readme: str) -> List[str]:
    blob = f"{lang} {' '.join(topics)} {desc} {readme[:500]}".lower()
    tracks: List[str] = []
    if any(k in blob for k in ("python", "sql", "pandas", "analytics", "dashboard", "etl", "data", "bi", "ml", "csv")):
        tracks.append("Data Analyst")
    if any(k in blob for k in ("kpi", "sla", "ops", "report", "excel", "business", "funnel")):
        tracks.append("Business Analyst")
    if any(k in blob for k in ("product", "workflow", "portal", "platform", "management", "saas")):
        tracks.append("Product Manager")
    if any(k in blob for k in ("java", "spring", "fastapi", "node", "react", "typescript", "api", "docker", "backend", "full", "c++", "js", "python")) or not tracks:
        tracks.insert(0, "SDE")
    return list(dict.fromkeys(tracks))


def _is_duplicate_project(repo_name: str, existing_names: Set[str]) -> bool:
    rn = _norm(repo_name)
    for alias in _EXISTING_ALIASES:
        an = _norm(alias)
        if an and (an in rn or rn in an):
            return True
    for ex in existing_names:
        en = _norm(ex)
        if en and (rn == en or rn in en or en in rn):
            return True
    return False


def _clean_bullet(text: str, max_len: int = 175) -> str:
    # Remove basic markdown formatting chars
    clean = re.sub(r"[*_`]+", "", text or "")
    clean = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", clean)
    clean = " ".join(clean.split())
    if len(clean) > max_len:
        clean = clean[: max_len - 3].rsplit(" ", 1)[0] + "..."
    return clean


def _build_tex_block(repo_name: str, tech: List[str], url: str, bullet: str) -> str:
    safe_name = latex_escape(repo_name.replace("-", " ").replace("_", " ").title())
    safe_tech = latex_escape(", ".join(tech[:6]) if tech else "Software Engineering")
    safe_bullet = latex_escape(bullet)
    safe_url = (url or "https://github.com/KaushikArora").replace("%", r"\%")
    return (
        f"%% PROJECT_START: {repo_name} %%\n"
        f"\\resumeProjectHeading\n"
        f"  {{{safe_name} $|$ \\emph{{{safe_tech}}}}}\n"
        f"  {{\\href{{{safe_url}}}{{GitHub}}}}\n"
        f"\\begin{{itemize}}\n"
        f"  \\small\n"
        f"  \\item {safe_bullet}\n"
        f"\\end{{itemize}}\n"
        f"%% PROJECT_END: {repo_name} %%\n"
    )


def append_tex_blocks(master_tex_path: Path, new_blocks: List[tuple[str, str]]) -> int:
    """Insert new project marker blocks before Leadership section if absent."""
    if not new_blocks or not master_tex_path.exists():
        return 0
    tex = master_tex_path.read_text(encoding="utf-8")
    to_add: List[str] = []
    for key, block in new_blocks:
        marker = f"%% PROJECT_START: {key} %%"
        if marker not in tex:
            to_add.append(block)
    if not to_add:
        return 0

    insert_text = "\n" + "\n".join(to_add) + "\n"
    anchor = "%----------LEADERSHIP"
    if anchor in tex:
        idx = tex.index(anchor)
        tex = tex[:idx] + insert_text + tex[idx:]
    else:
        tex = tex + "\n" + insert_text

    master_tex_path.write_text(tex, encoding="utf-8")
    return len(to_add)


def sync_github(
    username: str = "KaushikArora",
    profile_path: Path = PROFILE_PATH,
    master_tex_path: Path = MASTER_TEX_PATH,
) -> tuple[int, int]:
    """Return (new_profile_projects_added, new_tex_blocks_added)."""
    with profile_path.open("r", encoding="utf-8") as fh:
        profile = json.load(fh)

    existing_projects: List[Dict] = profile.setdefault("projects", [])
    existing_names = {p.get("name", "") for p in existing_projects}

    repos = fetch_repos(username)
    added_profile = 0
    tex_candidates: List[tuple[str, str]] = []

    for repo in repos:
        repo_name = (repo.get("name") or "").strip()
        if not repo_name or repo_name.lower() == username.lower():
            continue
        if _is_duplicate_project(repo_name, existing_names):
            continue

        desc = (repo.get("description") or "").strip()
        lang = (repo.get("language") or "").strip()
        topics = [t.strip() for t in repo.get("topics", []) if t.strip()]
        stars = int(repo.get("stargazers_count") or 0)
        html_url = (repo.get("html_url") or "").strip()
        readme = fetch_readme_excerpt(username, repo_name, max_chars=1500)

        summary = desc or (readme.splitlines()[0] if readme else "")
        bullet = _clean_bullet(summary) if summary else ""
        tech = list(dict.fromkeys([t for t in ([lang] + topics[:5]) if t]))
        tracks = infer_tracks(lang, topics, desc, readme)

        entry = {
            "name": repo_name,
            "source": "github",
            "url": html_url,
            "stars": stars,
            "primary_language": lang,
            "topics": topics,
            "tracks": tracks,
            "tech": tech,
            "highlights": [bullet] if bullet else [f"Public GitHub repository ({lang or 'code'})."],
            "readme_excerpt": readme,
        }
        existing_projects.append(entry)
        existing_names.add(repo_name)
        added_profile += 1

        if bullet and len(bullet) >= 20:
            tex_candidates.append((repo_name, _build_tex_block(repo_name, tech, html_url, bullet)))

    profile_path.write_text(json.dumps(profile, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    added_tex = append_tex_blocks(master_tex_path, tex_candidates)
    return added_profile, added_tex


def main() -> int:
    parser = argparse.ArgumentParser(description="Sync public GitHub repos into profile.json and master_resume.tex")
    parser.add_argument("--username", default="KaushikArora", help="GitHub username (default: KaushikArora)")
    parser.add_argument("--profile", type=Path, default=PROFILE_PATH)
    parser.add_argument("--master-tex", type=Path, default=MASTER_TEX_PATH)
    args = parser.parse_args()

    try:
        added_profile, added_tex = sync_github(args.username, args.profile, args.master_tex)
    except Exception as exc:
        print(f"[ERROR] GitHub sync failed: {exc}", file=sys.stderr)
        return 1

    print(
        f"[DONE] GitHub sync for '{args.username}': "
        f"added {added_profile} new repo(s) to profile.json, "
        f"{added_tex} new marker block(s) to master_resume.tex."
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

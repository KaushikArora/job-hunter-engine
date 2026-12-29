"""Stage 2: Deterministic local JD Matcher (zero LLM calls).

Scores each job 0-100 against config/profile.json and config/targets.json:
  - Core skill overlap:       45%
  - Role-track alignment:     25%
  - Entry-level/intern fit:   20% (penalizes 3+ years experience requirements)
  - India/Remote location:    10%
"""

from __future__ import annotations

import csv
from dataclasses import dataclass
from pathlib import Path
import re
from typing import Dict, List, Set, Tuple

from scrapers.models import CSV_COLUMNS


# Canonical project marker names matching %% PROJECT_START: <key> %% in master_resume.tex
PROJECT_CANONICAL_KEYS: Dict[str, str] = {
    "pulseai": "PulseAI",
    "nexus": "NEXUS",
    "finsight 360": "FinSight 360",
    "d2c data pipeline": "D2C Data Pipeline",
    "campaign content ops tracker": "Campaign Content Ops Tracker",
    "disaster management": "Disaster Management System",
    "internship management system": "Internship Management System",
}

# Curated normalized skill vocabulary for extracting missing JD keywords cleanly
_MARKET_SKILL_LEXICON: List[Tuple[str, str]] = [
    ("power bi", "Power BI"),
    ("tableau", "Tableau"),
    ("looker", "Looker"),
    ("dbt", "dbt"),
    ("airflow", "Airflow"),
    ("snowflake", "Snowflake"),
    ("bigquery", "BigQuery"),
    ("spark", "Apache Spark"),
    ("pyspark", "PySpark"),
    ("databricks", "Databricks"),
    ("graphql", "GraphQL"),
    ("grpc", "gRPC"),
    ("microservices", "Microservices"),
    ("system design", "System Design"),
    ("terraform", "Terraform"),
    ("kubernetes", "Kubernetes"),
    ("helm", "Helm"),
    ("jenkins", "Jenkins"),
    ("go ", "Go"),
    ("golang", "Go"),
    ("rust", "Rust"),
    ("ruby", "Ruby"),
    ("php", "PHP"),
    ("scala", "Scala"),
    ("r ", "R"),
    ("scikit-learn", "scikit-learn"),
    ("sklearn", "scikit-learn"),
    ("tensorflow", "TensorFlow"),
    ("pytorch", "PyTorch"),
    ("machine learning", "Machine Learning"),
    ("deep learning", "Deep Learning"),
    ("nlp", "NLP"),
    ("a/b testing", "A/B Testing"),
    ("ab testing", "A/B Testing"),
    ("product roadmap", "Product Roadmap"),
    ("prd", "PRD"),
    ("jira", "Jira"),
    ("confluence", "Confluence"),
    ("figma", "Figma"),
    ("mixpanel", "Mixpanel"),
    ("amplitude", "Amplitude"),
    ("google analytics", "Google Analytics"),
    ("ga4", "GA4"),
    ("salesforce", "Salesforce"),
    ("hubspot", "HubSpot"),
    ("sap", "SAP"),
    ("statistics", "Statistics"),
    ("regression", "Regression"),
    ("time series", "Time Series"),
    ("next.js", "Next.js"),
    ("nextjs", "Next.js"),
    ("angular", "Angular"),
    ("vue.js", "Vue.js"),
    ("django", "Django"),
    ("flask", "Flask"),
    ("elasticsearch", "Elasticsearch"),
    ("rabbitmq", "RabbitMQ"),
    ("prometheus", "Prometheus"),
    ("grafana", "Grafana"),
    ("datadog", "Datadog"),
    ("gcp", "GCP"),
    ("google cloud", "GCP"),
]

# Short-word regex patterns to avoid false positives (e.g., "go" inside "good")
_BOUNDARY_CACHE: Dict[str, re.Pattern] = {}


def _compile_kw(kw: str) -> re.Pattern:
    key = kw.lower().strip()
    if key not in _BOUNDARY_CACHE:
        escaped = re.escape(key)
        _BOUNDARY_CACHE[key] = re.compile(rf"(?<![a-z0-9]){escaped}(?![a-z0-9])", re.IGNORECASE)
    return _BOUNDARY_CACHE[key]


def _has_keyword(text: str, kw: str) -> bool:
    if not kw or not text:
        return False
    return bool(_compile_kw(kw).search(text))


def _flatten_profile_skills(profile: Dict) -> List[str]:
    """Extract clean searchable skill tokens from config/profile.json."""
    seen: Set[str] = set()
    skills: List[str] = []
    for _cat, items in profile.get("core_skills", {}).items():
        for raw in items:
            # Strip parenthetical notes like "SQL (Joins, Aggregations)" -> "SQL"
            base = re.sub(r"\([^)]*\)", "", raw).strip()
            candidates = [base]
            # Also add useful aliases
            low = base.lower()
            if low == "react.js":
                candidates.append("React")
            elif low == "node.js":
                candidates.append("Node")
            elif low == "express.js":
                candidates.append("Express")
            elif low == "microsoft excel":
                candidates.append("Excel")
            elif low == "microsoft azure":
                candidates.append("Azure")
            elif low == "dashboard development":
                candidates.extend(["Dashboard", "Dashboards"])
            elif low == "kpi trackers":
                candidates.append("KPI")
            elif low == "etl":
                candidates.append("ETL")
            elif low == "data pipelines":
                candidates.extend(["Data Pipeline", "ETL"])
            elif low == "cohort retention analysis":
                candidates.append("Cohort")
            elif low == "rest apis":
                candidates.extend(["REST API", "REST"])
            elif low == "llm/rag integration":
                candidates.extend(["LLM", "RAG"])
            elif low == "agile sprint workflows":
                candidates.append("Agile")
            for cand in candidates:
                c_low = cand.lower()
                if c_low and c_low not in seen:
                    seen.add(c_low)
                    skills.append(cand)
    return skills


def _canonical_project_key(name: str) -> str:
    low = (name or "").lower()
    for prefix, canonical in PROJECT_CANONICAL_KEYS.items():
        if prefix in low:
            return canonical
    return name.split("—")[0].split(":")[0].strip()


def rank_projects(
    title: str,
    description: str,
    recommended_track: str,
    profile: Dict,
    top_n: int = 3,
) -> List[str]:
    """Deterministically rank candidate projects by overlap with JD and track."""
    blob = f"{title} {description}"
    scored: List[Tuple[float, int, str]] = []
    for idx, proj in enumerate(profile.get("projects", [])):
        key = _canonical_project_key(proj.get("name", ""))
        score = 0.0
        # Track alignment bonus
        if recommended_track in proj.get("tracks", []):
            score += 4.0
        # Tech stack overlap
        for tech in proj.get("tech", []):
            clean = re.sub(r"\([^)]*\)", "", tech).strip()
            if _has_keyword(blob, clean):
                score += 2.0
            elif clean.lower() == "react.js" and _has_keyword(blob, "react"):
                score += 2.0
            elif clean.lower() == "express.js" and _has_keyword(blob, "express"):
                score += 2.0
        # Highlights keyword overlap
        for hl in proj.get("highlights", []):
            for word in ("cohort", "etl", "pipeline", "churn", "sla", "excel", "kpi", "dashboard", "rbac", "kafka", "llm", "audit", "mfa", "jwt", "docker", "ci/cd", "analytics", "mongo", "real-time"):
                if word in hl.lower() and _has_keyword(blob, word):
                    score += 1.0
        scored.append((score, -idx, key))

    scored.sort(reverse=True)
    return [item[2] for item in scored[:top_n]]


def score_role_track(title: str, description: str, targets: Dict) -> Tuple[str, float]:
    """Return (best_track, score_out_of_25)."""
    title_low = (title or "").lower()
    desc_low = (description or "")[:1500].lower()
    roles_map: Dict[str, List[str]] = targets.get("roles", {})

    best_track = "Other"
    best_raw = 0.0

    for track, keywords in roles_map.items():
        pts = 0.0
        for kw in keywords:
            if _has_keyword(title_low, kw):
                pts += 5.0
            elif _has_keyword(desc_low, kw):
                pts += 1.2
        if pts > best_raw:
            best_raw = pts
            best_track = track

    if best_raw >= 5.0:
        return best_track, 25.0
    if best_raw >= 2.4:
        return best_track, 18.0
    if best_raw >= 1.2:
        return best_track, 12.0
    return "Other", 4.0


def score_seniority(title: str, description: str, targets: Dict) -> float:
    """Return entry-level/fresher/intern fit out of 20. Penalizes 3+ years."""
    title_low = (title or "").lower()
    blob = f"{title_low} {(description or '')[:2500].lower()}"

    score = 12.0  # neutral baseline for unspecified roles

    # Positive entry-level signals
    include_hits = sum(1 for kw in targets.get("seniority_include", []) if _has_keyword(blob, kw))
    title_include = any(_has_keyword(title_low, kw) for kw in targets.get("seniority_include", []))
    if title_include:
        score = 20.0
    elif include_hits >= 2:
        score = 18.0
    elif include_hits == 1:
        score = 15.0

    # Negative title seniority signals
    for exc in targets.get("seniority_exclude", []):
        if _has_keyword(title_low, exc.strip()):
            score = min(score, 4.0)

    # Check explicit years-of-experience patterns in description (e.g. "3+ years", "5-7 years")
    yr_matches = re.findall(r"(\d+)\s*(?:\+|to|-|–)?\s*(?:\d+)?\s*(?:years|yrs)\s*(?:of\s+)?experience", blob)
    max_req = max((int(m) for m in yr_matches), default=0)
    if max_req >= 5:
        score = min(score, 2.0)
    elif max_req >= 3:
        score = min(score, 6.0)
    elif max_req == 2 and not title_include:
        score = min(score, 12.0)

    return round(max(0.0, min(20.0, score)), 1)


def score_location(location: str, description: str, targets: Dict) -> float:
    """Return India/Remote location fit out of 10."""
    loc_low = (location or "").lower()
    desc_head = (description or "")[:400].lower()

    india_cities = [
        "india", "bangalore", "bengaluru", "hyderabad", "pune", "mumbai",
        "gurgaon", "gurugram", "noida", "delhi", "ncr", "chennai",
        "kolkata", "chandigarh", "patiala", "amritsar", "ahmedabad", "jaipur",
    ]
    if any(_has_keyword(loc_low, c) for c in india_cities):
        return 10.0
    if _has_keyword(loc_low, "worldwide") or _has_keyword(loc_low, "anywhere"):
        return 10.0
    if "remote" in loc_low:
        # Check if restricted strictly to non-India regions
        restricted = ("usa only", "us only", "north america only", "eu only", "europe only", "uk only", "canada only")
        if any(r in loc_low for r in restricted):
            return 2.0
        return 8.5
    if any(_has_keyword(loc_low, r) for r in ("apac", "asia")):
        return 7.5
    if any(_has_keyword(desc_head, c) for c in india_cities):
        return 8.0
    return 2.0


def extract_missing_keywords(title: str, description: str, profile_skills: List[str], limit: int = 5) -> List[str]:
    """Identify high-signal JD keywords not currently present in profile.json."""
    blob = f"{title} {description}"
    profile_low = {s.lower() for s in profile_skills}
    missing: List[str] = []
    seen: Set[str] = set()

    for pat, label in _MARKET_SKILL_LEXICON:
        key = label.lower()
        if key in profile_low or key in seen:
            continue
        if _has_keyword(blob, pat.strip()):
            seen.add(key)
            missing.append(label)
            if len(missing) >= limit:
                break
    return missing


@dataclass
class MatchResult:
    match_score: int
    recommended_track: str
    top_projects: List[str]
    missing_keywords: List[str]
    status: str
    breakdown: Dict[str, float]


# Primary languages not in Kaushik's profile.json; heavy penalty when required in title.
_UNSUPPORTED_TITLE_LANGUAGES: Tuple[str, ...] = (
    "go",
    "golang",
    "ruby",
    "rust",
    "php",
    "swift",
    "kotlin",
    ".net",
    "c#",
)

# Seniority keywords that incur a -20 title penalty so only fresher/intern/0-1 YOE hit SHORTLISTED.
_PENALIZED_TITLE_SENIORITY: Tuple[str, ...] = (
    "intermediate",
    "mid-level",
    "mid level",
    "senior",
    "staff",
    "lead",
    "principal",
)

# Numeric / level mid-to-senior titles that incur a -25 penalty.
_LEVEL_PENALTY_RE = re.compile(
    r"(?<![a-z0-9])("
    r"sde\s*[-–]?\s*[234]|"
    r"engineer\s*[-–]?\s*[234]|"
    r"developer\s*[-–]?\s*[234]|"
    r"ii|iii|iv|"
    r"l4|l5|l6"
    r")(?![a-z0-9])",
    re.IGNORECASE,
)


def _title_level_penalty(title: str) -> float:
    """Apply -25 penalty for mid/senior numeric levels or non-PM 'Manager' titles."""
    title_low = (title or "").lower()
    if _LEVEL_PENALTY_RE.search(title_low):
        return 25.0
    if _has_keyword(title_low, "manager"):
        if "product manager" not in title_low and "associate product manager" not in title_low:
            return 25.0
    return 0.0


def _title_language_penalty(title: str) -> float:
    title_low = (title or "").lower()
    for lang in _UNSUPPORTED_TITLE_LANGUAGES:
        if lang == ".net":
            if re.search(r"(?<![a-z0-9])\.net(?![a-z0-9])", title_low):
                return 25.0
        elif lang == "c#":
            if re.search(r"(?<![a-z0-9])c#(?![a-z0-9])", title_low):
                return 25.0
        elif _has_keyword(title_low, lang):
            return 25.0
    return 0.0


def _title_seniority_penalty(title: str) -> float:
    title_low = (title or "").lower()
    for word in _PENALIZED_TITLE_SENIORITY:
        if _has_keyword(title_low, word):
            return 20.0
    return 0.0


def score_job(row: Dict[str, str], profile: Dict, targets: Dict) -> MatchResult:
    """Compute deterministic 0-100 score and metadata for a single job row."""
    title = row.get("title", "")
    location = row.get("location", "")
    description = row.get("description", "")
    blob = f"{title} {description}"

    profile_skills = _flatten_profile_skills(profile)
    matched_skills = [s for s in profile_skills if _has_keyword(blob, s)]

    # 1. Core skill overlap (45%): 7+ matched profile skills earns full 45 pts
    skill_score = min(45.0, (len(matched_skills) / 7.0) * 45.0)
    # 2. Role-track alignment (25%)
    rec_track, track_score = score_role_track(title, description, targets)
    # 3. Entry-level/fresher/intern fit (20%)
    seniority_score = score_seniority(title, description, targets)
    # 4. India/Remote location fit (10%)
    location_score = score_location(location, description, targets)

    lang_penalty = _title_language_penalty(title)
    seniority_penalty = _title_seniority_penalty(title)
    level_penalty = _title_level_penalty(title)

    raw_total = (
        skill_score
        + track_score
        + seniority_score
        + location_score
        - lang_penalty
        - seniority_penalty
        - level_penalty
    )
    total = round(max(0.0, min(100.0, raw_total)))

    if total >= 70:
        status = "SHORTLISTED"
    elif total >= 50:
        status = "REVIEW"
    else:
        status = "SKIP"

    top_projects = rank_projects(title, description, rec_track, profile, top_n=3)
    missing = extract_missing_keywords(title, description, profile_skills, limit=5)

    return MatchResult(
        match_score=int(total),
        recommended_track=rec_track,
        top_projects=top_projects,
        missing_keywords=missing,
        status=status,
        breakdown={
            "skills": round(skill_score, 1),
            "track": round(track_score, 1),
            "seniority": round(seniority_score, 1),
            "location": round(location_score, 1),
            "language_penalty": -lang_penalty,
            "seniority_penalty": -seniority_penalty,
            "level_penalty": -level_penalty,
            "matched_count": float(len(matched_skills)),
        },
    )


def match_tracker_csv(
    csv_path: Path,
    profile: Dict,
    targets: Dict,
    rescore_all: bool = False,
) -> List[Dict[str, str]]:
    """Read jobs_tracker.csv, score unscored rows (or all if rescore_all), and save back."""
    if not csv_path.exists():
        raise FileNotFoundError(f"Tracker CSV not found: {csv_path}")

    with csv_path.open("r", newline="", encoding="utf-8") as fh:
        reader = csv.DictReader(fh)
        rows: List[Dict[str, str]] = [dict(r) for r in reader]

    updated: List[Dict[str, str]] = []
    for row in rows:
        already_scored = bool((row.get("match_score") or "").strip())
        if rescore_all or not already_scored:
            result = score_job(row, profile, targets)
            row["match_score"] = str(result.match_score)
            row["recommended_track"] = result.recommended_track
            row["top_projects"] = "; ".join(result.top_projects)
            row["missing_keywords"] = ", ".join(result.missing_keywords)
            row["status"] = result.status
            updated.append(row)

    # Normalize every row to CSV_COLUMNS so older rows gain new columns cleanly
    with csv_path.open("w", newline="", encoding="utf-8") as fh:
        writer = csv.DictWriter(fh, fieldnames=CSV_COLUMNS)
        writer.writeheader()
        for row in rows:
            writer.writerow({col: str(row.get(col, "")) for col in CSV_COLUMNS})

    return updated

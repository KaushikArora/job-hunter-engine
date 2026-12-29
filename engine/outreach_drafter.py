"""Stage 3: Formal, polished cold email and LinkedIn note drafter (never auto-sent).

Rules:
- Formal opening: 'Dear <FirstName>,' or 'Dear <Company> Hiring Team,'
- Target length: ~105-135 words per cold email (structured bullet points).
- ZERO CGPA / GPA mentions anywhere in cold emails or LinkedIn notes.
- ZERO banned terms (Linux, Pytest).
- Saves both .md and structured .json sidecar for gmail_engine.py.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Dict, List, Tuple

from .resume_tailor import slugify


_PROJECT_BULLETS: Dict[str, str] = {
    "PulseAI": (
        "PulseAI: built an event-driven Kafka and PostgreSQL telemetry pipeline "
        "with Redis caching, Docker containerization, and LLM evaluation checks"
    ),
    "NEXUS": (
        "NEXUS: designed a 12-entity Spring Boot backend exposing 50+ REST APIs "
        "with RBAC, MFA, JWT authentication, and asynchronous Kafka processing"
    ),
    "FinSight 360": (
        "FinSight 360: developed a FastAPI and PostgreSQL Customer 360 workbench "
        "across 100 accounts with Redis caching, churn scoring, and audit logging"
    ),
    "D2C Data Pipeline": (
        "D2C Data Pipeline: automated a Python/SQL Airflow ETL pipeline for cohort retention "
        "and 14-day demand forecasting, paired with a read-only NL-to-SQL assistant"
    ),
    "Campaign Content Ops Tracker": (
        "Campaign Content Ops Tracker: built an SLA compliance dashboard with a 4-point QA gate "
        "and automated three-sheet Excel executive exports"
    ),
    "Disaster Management System": (
        "Disaster Management System: built a multi-role incident reporting and resource allocation "
        "platform using React, TypeScript, Node.js, and MongoDB"
    ),
    "Internship Management System": (
        "Internship Management System: created an application portal using MongoDB aggregation "
        "pipelines for live funnel and acceptance-rate metrics"
    ),
    "talentscope-ai": (
        "TalentScope AI: built a NumPy semantic ranking engine over 500 synthetic profiles "
        "with 4/5ths fairness auditing and a SHA-256 audit chain"
    ),
    "govtech-portal-adapter": (
        "GovTech Portal Adapter: engineered a stateless Python and AWS Lambda adapter framework "
        "with explicit verification and irreversible-action guards"
    ),
}

_SHORT_HOOKS: Dict[str, str] = {
    "PulseAI": "built a Kafka/PostgreSQL telemetry pipeline with Redis",
    "NEXUS": "built a 50+ API Spring Boot backend with RBAC and Kafka",
    "FinSight 360": "built a PostgreSQL/FastAPI churn workbench over 100 accounts",
    "D2C Data Pipeline": "built Python/SQL cohort ETL and an NL-to-SQL hub",
    "Campaign Content Ops Tracker": "built an SLA tracker with automated Excel exports",
    "Disaster Management System": "built a real-time React/MongoDB response platform",
    "Internship Management System": "built a React/MongoDB portal with live metrics",
    "talentscope-ai": "built an explainable NLP ranking engine in Python",
    "govtech-portal-adapter": "built a stateless Python/AWS Lambda portal adapter",
}


def _clean_role(title: str) -> str:
    return " ".join((title or "this position").split())[:60].strip()


def _clean_company(company: str) -> str:
    return " ".join((company or "your organization").split())[:45].strip()


def _formal_greeting(row: Dict[str, str]) -> str:
    contact_name = " ".join((row.get("contact_name") or "").split())
    if contact_name and not contact_name.startswith("["):
        return f"Dear {contact_name.split()[0]},"
    company = _clean_company(row.get("company", ""))
    return f"Dear {company} Hiring Team,"


def _project_bullet(proj_key: str, profile: Dict) -> str:
    if proj_key in _PROJECT_BULLETS:
        return _PROJECT_BULLETS[proj_key]
    for proj in profile.get("projects", []):
        name = (proj.get("name") or "").strip()
        if proj_key and proj_key.lower() in name.lower():
            desc = (proj.get("highlights") or [""])[0].rstrip(".")
            if desc:
                return f"{name}: {desc[0].lower() + desc[1:]}" if len(desc) > 2 else name
            return name
    return _PROJECT_BULLETS["PulseAI"]


def _short_hook(proj_key: str) -> str:
    return _SHORT_HOOKS.get(proj_key, _SHORT_HOOKS["PulseAI"])


def _internship_bullet(row: Dict[str, str]) -> str:
    track = (row.get("recommended_track") or row.get("role_track") or "").lower()
    if "data" in track or "business" in track:
        return (
            "Software & Data Engineering Intern at Xebia IT Architects (Java/Spring Boot, "
            "SQL query tuning, React), and cut onboarding turnaround by 25% at Vue 360 Infra."
        )
    if "product" in track:
        return (
            "Software & Product Delivery Intern at Xebia IT Architects (Spring Boot, React, "
            "Agile sprints with PM/QA), and drove a 25% onboarding improvement at Vue 360 Infra."
        )
    return (
        "Prior Software & Data Engineering Intern at Xebia IT Architects, shipping LMS "
        "microservices and features across Spring Boot, SQL, and React in Agile CI/CD sprints."
    )


def build_cold_email(row: Dict[str, str], profile: Dict) -> Tuple[str, str]:
    """Return (subject, body) in formal ~105-135 word tone, strictly zero CGPA."""
    cand = profile.get("candidate", {})
    name = cand.get("name", "Candidate")
    phone = cand.get("phone", "")
    linkedin = cand.get("linkedin", "")
    github = cand.get("github", "")
    contact_line = " | ".join(part for part in (phone, linkedin, github) if part)

    company = _clean_company(row.get("company", ""))
    title = _clean_role(row.get("title", ""))
    top_projs: List[str] = [p.strip() for p in (row.get("top_projects") or "").split(";") if p.strip()]
    primary_proj = top_projs[0] if top_projs else "PulseAI"
    secondary_proj = top_projs[1] if len(top_projs) > 1 else ""

    greeting = _formal_greeting(row)
    intern_line = _internship_bullet(row)
    proj_line = _project_bullet(primary_proj, profile)
    proj_clause = f"Relevant project work: {proj_line}."
    if secondary_proj and secondary_proj != primary_proj:
        short_sec = _short_hook(secondary_proj)
        proj_clause = f"Key projects: {proj_line}; also {short_sec} ({secondary_proj})."

    subject = f"Application for {title} at {company} — {name}"

    body = (
        f"{greeting}\n\n"
        f"I am writing to express my interest in the {title} opportunity at {company}.\n\n"
        f"- Final-year B.E. Computer Science student at Thapar Institute of Engineering & Technology (TIET).\n"
        f"- {intern_line}\n"
        f"- {proj_clause}\n\n"
        f"I have attached my tailored resume for your review. I would welcome the opportunity to "
        f"discuss how my background aligns with your team's needs and am happy to share any additional details.\n\n"
        f"Best regards,\n"
        f"{name}" + (f"\n{contact_line}" if contact_line else "")
    )

    return subject, body


def build_linkedin_note(row: Dict[str, str], profile: Dict) -> str:
    """Return a concise, formal LinkedIn connection note strictly under 280 characters (no CGPA)."""
    name = profile.get("candidate", {}).get("name", "Kaushik Arora")
    first_name = name.split()[0]
    company = _clean_company(row.get("company", ""))
    title = _clean_role(row.get("title", ""))
    top_proj = (row.get("top_projects") or "").split(";")[0].strip() or "PulseAI"
    hook = _short_hook(top_proj)

    contact_name = " ".join((row.get("contact_name") or "").split())
    greeting = f"Dear {contact_name.split()[0]}," if contact_name and not contact_name.startswith("[") else f"Dear {company} team,"

    note = (
        f"{greeting} I am writing regarding the {title} role at {company}. "
        f"Final-year CS at TIET (ex-Xebia intern); {hook}. "
        f"I would appreciate connecting. - {first_name}"
    )
    if len(note) >= 280:
        note = (
            f"{greeting} Interested in {title} at {company}. "
            f"TIET CS, ex-Xebia intern; {hook}. Happy to connect. - {first_name}"
        )
    if len(note) >= 280:
        note = note[:276].rstrip() + "..."
    return note


def draft_outreach(
    row: Dict[str, str],
    profile: Dict,
    output_dir: Path,
) -> Path:
    """Save outreach drafts as both Markdown (.md) and structured JSON (.json)."""
    output_dir.mkdir(parents=True, exist_ok=True)
    job_id = row.get("job_id", "unknown")
    company = row.get("company", "company")
    title = row.get("title", "role")

    subject, email_body = build_cold_email(row, profile)
    li_note = build_linkedin_note(row, profile)

    email_words = len(email_body.split())
    li_chars = len(li_note)

    base = f"{slugify(company, 22)}_{slugify(title, 26)}_{job_id}"
    md_path = output_dir / f"{base}.md"
    json_path = output_dir / f"{base}.json"

    payload = {
        "job_id": job_id,
        "company": company,
        "title": title,
        "track": row.get("recommended_track", row.get("role_track", "")),
        "match_score": row.get("match_score", ""),
        "subject": subject,
        "body": email_body,
        "email_word_count": email_words,
        "linkedin_note": li_note,
        "linkedin_char_count": li_chars,
        "tailored_pdf_path": row.get("tailored_pdf_path", ""),
    }
    json_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")

    content = "\n".join([
        f"# Outreach Drafts: {company} — {title}",
        "",
        f"- **Job ID:** `{job_id}`",
        f"- **Track:** {payload['track']}",
        f"- **Match Score:** {payload['match_score']}/100",
        f"- **Structured JSON:** `{json_path.name}`",
        "- **Status:** Draft only — review before sending.",
        "",
        "## Cold Email",
        f"**Subject:** {subject}",
        f"**Word count:** {email_words} words",
        "",
        "```text",
        email_body,
        "```",
        "",
        "## LinkedIn Connection Note",
        f"**Character count:** {li_chars}/280",
        "",
        "```text",
        li_note,
        "```",
        "",
    ])

    md_path.write_text(content, encoding="utf-8")
    return md_path

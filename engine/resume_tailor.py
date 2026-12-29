"""Stage 3: Deterministic LaTeX resume tailor with strict project & content assertions."""

from __future__ import annotations

from pathlib import Path
import re
from typing import Dict, List, Set, Tuple


_PROJECT_BLOCK_RE = re.compile(
    r"(%% PROJECT_START: (?P<name>[^%]+?) %%\r?\n)(?P<body>.*?)(%% PROJECT_END: (?P=name) %%)",
    re.DOTALL,
)
_SKILLS_BLOCK_RE = re.compile(
    r"(%% SKILLS_START %%\r?\n)(?P<body>.*?)(%% SKILLS_END %%)",
    re.DOTALL,
)
_SKILL_LINE_RE = re.compile(r"^\\textbf\{(?P<cat>[^}]+):\}\s*(?P<items>.+?)(\s*\\\\)?$")
_HEADING_TITLE_RE = re.compile(r"\\textbf\{([^}|]+)")
_BANNED_TERMS_RE = re.compile(r"\b(linux|pytest)\b", re.IGNORECASE)


def slugify(text: str, max_len: int = 28) -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", (text or "").lower()).strip("_")
    return (slug[:max_len].strip("_")) or "item"


def _norm_title(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", (title or "").lower())


def _reorder_skills_block(skills_body: str, jd_text: str) -> Tuple[str, List[str]]:
    """Reorder skill categories and items so JD-matched skills appear first."""
    jd_low = (jd_text or "").lower()
    lines = skills_body.splitlines()
    prefix_lines: List[str] = []
    skill_entries: List[Tuple[int, int, str, str, List[str]]] = []
    matched_skills: List[str] = []

    for idx, line in enumerate(lines):
        stripped = line.strip()
        if not stripped:
            continue
        m = _SKILL_LINE_RE.match(stripped)
        if not m:
            prefix_lines.append(stripped)
            continue
        cat = m.group("cat").strip()

        # Preserve parenthetical items that contain commas by checking balanced parens
        merged_items: List[str] = []
        buf = ""
        depth = 0
        for part in m.group("items").split(","):
            chunk = part.strip()
            depth += chunk.count("(") - chunk.count(")")
            buf = f"{buf}, {chunk}" if buf else chunk
            if depth <= 0:
                if buf.strip():
                    merged_items.append(buf.strip())
                buf = ""
                depth = 0
        if buf.strip():
            merged_items.append(buf.strip())

        matched_items: List[str] = []
        unmatched_items: List[str] = []
        for item in merged_items:
            token = re.sub(r"\([^)]*\)", "", item).replace(r"\&", "&").strip().lower()
            aliases = [token]
            if token == "react.js":
                aliases.append("react")
            elif token == "node.js":
                aliases.append("node")
            elif token == "express.js":
                aliases.append("express")
            elif token == "microsoft excel":
                aliases.append("excel")
            elif token == "microsoft azure":
                aliases.append("azure")
            elif token == "rest apis":
                aliases.extend(["rest api", "rest"])
            elif token == "etl pipelines":
                aliases.append("etl")
            elif token == "dashboard development":
                aliases.extend(["dashboard", "dashboards"])
            elif token == "kpi trackers":
                aliases.append("kpi")
            elif token == "cohort retention analysis":
                aliases.append("cohort")

            hit = any(
                re.search(rf"(?<![a-z0-9]){re.escape(a)}(?![a-z0-9])", jd_low)
                for a in aliases
                if a
            )
            if hit:
                matched_items.append(item)
                matched_skills.append(item.replace(r"\&", "&"))
            else:
                unmatched_items.append(item)

        reordered = matched_items + unmatched_items
        skill_entries.append((len(matched_items), -idx, cat, ", ".join(reordered), matched_items))

    skill_entries.sort(key=lambda e: (e[0], e[1]), reverse=True)

    out_lines: List[str] = list(prefix_lines)
    for i, (_hits, _neg_idx, cat, items_str, _m) in enumerate(skill_entries):
        suffix = r" \\" if i < len(skill_entries) - 1 else ""
        out_lines.append(rf"\textbf{{{cat}:}} {items_str}{suffix}")

    return "\n".join(out_lines) + "\n", matched_skills


def _select_projects(tex: str, desired_keys: List[str], max_projects: int = 3) -> Tuple[str, List[str]]:
    """Strip ALL unselected project blocks and keep strictly up to max_projects unique projects."""
    matches = list(_PROJECT_BLOCK_RE.finditer(tex))
    if not matches:
        raise ValueError("No %% PROJECT_START: ... %% markers found in master_resume.tex")

    available: Dict[str, str] = {}
    for m in matches:
        key = m.group("name").strip()
        if key not in available:
            available[key] = m.group(0)

    selected_keys: List[str] = []
    seen_norm: Set[str] = set()

    def _try_add(candidate_key: str) -> None:
        if len(selected_keys) >= max_projects:
            return
        norm = _norm_title(candidate_key)
        if candidate_key in available and norm not in seen_norm:
            selected_keys.append(candidate_key)
            seen_norm.add(norm)

    for dk in desired_keys:
        clean_dk = dk.strip().lower()
        for ak in available:
            if ak.lower() == clean_dk:
                _try_add(ak)
                break

    for ak in available:
        _try_add(ak)

    combined_projects = "\n\n".join(available[k] for k in selected_keys)

    # Replace first block with the selected 3 and cleanly remove ALL other blocks anywhere in file.
    first_inserted = False

    def _repl(match: re.Match) -> str:
        nonlocal first_inserted
        if not first_inserted:
            first_inserted = True
            return combined_projects
        return ""

    updated_tex = _PROJECT_BLOCK_RE.sub(_repl, tex)
    # Collapse excessive blank lines left behind by removed blocks
    updated_tex = re.sub(r"\n{3,}", "\n\n", updated_tex)
    return updated_tex, selected_keys


def validate_tailored_tex(tex: str) -> Tuple[int, List[str]]:
    """Hard validation guard on every generated .tex file.

    Raises ValueError if:
      - kept project count is not strictly 2 or 3
      - duplicate project marker names or titles exist
      - banned terms (Linux, Pytest) appear anywhere in the .tex
    """
    blocks = list(_PROJECT_BLOCK_RE.finditer(tex))
    count = len(blocks)
    if count not in (2, 3):
        raise ValueError(f"Expected 2 or 3 project blocks in tailored .tex, found {count}.")

    seen_markers: Set[str] = set()
    seen_titles: Set[str] = set()
    names: List[str] = []
    for b in blocks:
        name = b.group("name").strip()
        n_key = _norm_title(name)
        if n_key in seen_markers:
            raise ValueError(f"Duplicate project marker found in tailored .tex: {name}")
        seen_markers.add(n_key)
        names.append(name)

        tm = _HEADING_TITLE_RE.search(b.group("body"))
        if tm:
            t_key = _norm_title(tm.group(1))
            if t_key in seen_titles:
                raise ValueError(f"Duplicate project heading found in tailored .tex: {tm.group(1)}")
            seen_titles.add(t_key)

    banned = _BANNED_TERMS_RE.findall(tex)
    if banned:
        raise ValueError(f"Banned term(s) found in tailored .tex: {sorted(set(b.lower() for b in banned))}")

    return count, names


def tailor_resume(
    row: Dict[str, str],
    master_tex_path: Path,
    output_dir: Path,
) -> Tuple[Path, Path]:
    """Generate validated tailored .tex and tailoring_notes.md for one job row."""
    if not master_tex_path.exists():
        raise FileNotFoundError(f"master_resume.tex not found at: {master_tex_path}")

    tex = master_tex_path.read_text(encoding="utf-8")
    output_dir.mkdir(parents=True, exist_ok=True)

    job_id = row.get("job_id", "unknown")
    company = row.get("company", "company")
    title = row.get("title", "role")
    jd_text = f"{title}\n{row.get('description', '')}"

    raw_projects = [p.strip() for p in (row.get("top_projects") or "").split(";") if p.strip()]
    tailored_tex, selected_projects = _select_projects(tex, raw_projects, max_projects=3)

    matched_skills: List[str] = []
    sm = _SKILLS_BLOCK_RE.search(tailored_tex)
    if sm:
        new_body, matched_skills = _reorder_skills_block(sm.group("body"), jd_text)
        tailored_tex = (
            tailored_tex[: sm.start()]
            + sm.group(1)
            + new_body
            + sm.group(3)
            + tailored_tex[sm.end() :]
        )

    # Hard assertion gate before writing output
    validated_count, validated_names = validate_tailored_tex(tailored_tex)

    base_name = f"{slugify(company, 22)}_{slugify(title, 26)}_{job_id}"
    tex_path = output_dir / f"{base_name}.tex"
    notes_path = output_dir / f"{base_name}_tailoring_notes.md"

    tex_path.write_text(tailored_tex, encoding="utf-8")

    missing_list = [k.strip() for k in (row.get("missing_keywords") or "").split(",") if k.strip()]
    notes_lines = [
        f"# Tailoring Notes: {company} — {title}",
        "",
        f"- **Job ID:** `{job_id}`",
        f"- **Match Score:** {row.get('match_score', 'N/A')}/100 ({row.get('status', '')})",
        f"- **Recommended Track:** {row.get('recommended_track', row.get('role_track', ''))}",
        f"- **Tailored TeX:** `{tex_path.name}` ({validated_count} verified unique projects)",
        "",
        "## Selected Top 3 Projects",
    ]
    for p in validated_names:
        notes_lines.append(f"- {p}")

    notes_lines.extend(["", "## Matched Skills Prioritized First"])
    if matched_skills:
        notes_lines.append(", ".join(dict.fromkeys(matched_skills)))
    else:
        notes_lines.append("None detected automatically.")

    notes_lines.extend(["", "## Missing Keywords to Weave In (Only If True)"])
    if missing_list:
        for kw in missing_list:
            notes_lines.append(f"- {kw}")
    else:
        notes_lines.append("No major missing keywords detected from lexicon.")

    notes_lines.extend([
        "",
        "## Before Compiling on Overleaf",
        "1. Review the 3 selected projects and verify every metric matches your real work.",
        "2. Check if any missing keyword above genuinely belongs in a bullet you already did.",
        "3. Confirm the PDF fits cleanly on strictly 1 page.",
    ])

    notes_path.write_text("\n".join(notes_lines) + "\n", encoding="utf-8")
    return tex_path, notes_path

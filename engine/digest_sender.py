"""Daily Apply Queue Digest sender.

Sends a single clean HTML + plain-text email to the candidate's own Gmail address
listing the top 10-20 freshest SHORTLISTED / READY_TO_SEND / DRAFTED / SENT roles
with direct clickable application form URLs and matched tailored PDF filenames.

Usage:
  python engine/digest_sender.py --dry-run
  python engine/digest_sender.py --limit 15
"""

from __future__ import annotations

import argparse
import base64
import csv
from datetime import datetime, timezone
from email.message import EmailMessage
from html import escape
from pathlib import Path
import sys
from typing import Dict, List, Tuple

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from engine.gmail_engine import build_gmail_service
from scrapers.storage import ensure_tracker_exists
from scrapers.text_utils import load_json_config


TRACKER_CSV = ROOT / "data" / "jobs_tracker.csv"
CONFIG_DIR = ROOT / "config"


def _is_intern_or_fresher(title: str) -> bool:
    t = (title or "").lower()
    return any(k in t for k in ("intern", "fresher", "new grad", "graduate", "trainee", "associate"))


def _display_status(row: Dict[str, str]) -> str:
    raw = (row.get("status") or "").strip().upper()
    has_email = bool((row.get("contact_email") or "").strip())
    if raw == "SENT":
        return "SENT"
    if raw == "DRAFTED":
        return "DRAFTED"
    if raw == "REPLIED":
        return "REPLIED"
    if not has_email:
        return "Needs Contact"
    return raw or "READY_TO_SEND"


def select_digest_rows(csv_path: Path, limit: int = 15) -> List[Dict[str, str]]:
    """Select top 10-20 high-match roles sorted by intern/fresher priority and match_score."""
    ensure_tracker_exists(csv_path)
    with csv_path.open("r", newline="", encoding="utf-8") as fh:
        rows = [dict(r) for r in csv.DictReader(fh)]

    candidates = [
        r for r in rows
        if (r.get("status") or "").upper() in {"SHORTLISTED", "READY_TO_SEND", "DRAFTED", "SENT"}
    ]
    candidates.sort(
        key=lambda r: (
            1 if _is_intern_or_fresher(r.get("title", "")) else 0,
            int(r.get("match_score") or 0),
            r.get("ingested_at") or "",
        ),
        reverse=True,
    )
    return candidates[:limit]


def build_digest_content(rows: List[Dict[str, str]]) -> Tuple[str, str, str]:
    """Return (subject, plain_text_body, html_body)."""
    today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
    subject = f"Daily Apply Queue ({today}) — {len(rows)} Fresh High-Match Roles"

    plain_lines = [
        subject,
        "=" * len(subject),
        "",
    ]
    if not rows:
        plain_lines.append("No new SHORTLISTED / READY_TO_SEND roles found today.")
    else:
        for i, row in enumerate(rows, start=1):
            company = (row.get("company") or "Unknown").strip()
            title = (row.get("title") or "Untitled").strip()
            score = (row.get("match_score") or "N/A").strip()
            track = (row.get("recommended_track") or row.get("role_track") or "").strip()
            apply_url = (row.get("url") or "").strip() or "(manual paste — no URL)"
            pdf_raw = (row.get("tailored_pdf_path") or "").strip()
            pdf_name = Path(pdf_raw).name if pdf_raw else "(not compiled yet)"
            status = _display_status(row)

            plain_lines.extend([
                f"{i}. {company} — {title}",
                f"   Score: {score}/100 | Track: {track} | Status: {status}",
                f"   Apply URL: {apply_url}",
                f"   Resume PDF: {pdf_name}",
                "",
            ])

    plain_body = "\n".join(plain_lines)

    html_rows = []
    for i, row in enumerate(rows, start=1):
        company = escape((row.get("company") or "Unknown").strip())
        title = escape((row.get("title") or "Untitled").strip())
        score = escape((row.get("match_score") or "N/A").strip())
        track = escape((row.get("recommended_track") or row.get("role_track") or "").strip())
        raw_url = (row.get("url") or "").strip()
        if raw_url.startswith(("http://", "https://")):
            link_html = f'<a href="{escape(raw_url)}" target="_blank">Apply Form</a>'
        else:
            link_html = "<span>(manual)</span>"
        pdf_raw = (row.get("tailored_pdf_path") or "").strip()
        pdf_name = escape(Path(pdf_raw).name if pdf_raw else "—")
        status = escape(_display_status(row))

        html_rows.append(
            f"<tr>"
            f"<td style='padding:8px;border:1px solid #ddd;'>{i}</td>"
            f"<td style='padding:8px;border:1px solid #ddd;'><b>{company}</b><br>{title}</td>"
            f"<td style='padding:8px;border:1px solid #ddd;text-align:center;'><b>{score}</b><br><small>{track}</small></td>"
            f"<td style='padding:8px;border:1px solid #ddd;text-align:center;'>{link_html}</td>"
            f"<td style='padding:8px;border:1px solid #ddd;font-family:monospace;font-size:12px;'>{pdf_name}</td>"
            f"<td style='padding:8px;border:1px solid #ddd;text-align:center;'>{status}</td>"
            f"</tr>"
        )

    table_body = "\n".join(html_rows) if html_rows else (
        "<tr><td colspan='6' style='padding:12px;border:1px solid #ddd;'>No high-match roles today.</td></tr>"
    )

    html_body = f"""<!DOCTYPE html>
<html>
<body style="font-family:Arial,Helvetica,sans-serif;color:#111;line-height:1.45;">
  <h2 style="margin-bottom:4px;">{escape(subject)}</h2>
  <p style="margin-top:0;color:#555;">Sorted by intern/fresher priority, then deterministic match score.</p>
  <table style="border-collapse:collapse;width:100%;font-size:13px;">
    <thead>
      <tr style="background:#f3f4f6;">
        <th style="padding:8px;border:1px solid #ddd;text-align:left;">#</th>
        <th style="padding:8px;border:1px solid #ddd;text-align:left;">Company &amp; Role</th>
        <th style="padding:8px;border:1px solid #ddd;">Score / Track</th>
        <th style="padding:8px;border:1px solid #ddd;">Apply</th>
        <th style="padding:8px;border:1px solid #ddd;text-align:left;">Tailored PDF</th>
        <th style="padding:8px;border:1px solid #ddd;">Status</th>
      </tr>
    </thead>
    <tbody>
      {table_body}
    </tbody>
  </table>
</body>
</html>"""

    return subject, plain_body, html_body


def send_daily_digest(
    csv_path: Path = TRACKER_CSV,
    profile_path: Path = CONFIG_DIR / "profile.json",
    limit: int = 15,
    dry_run: bool = False,
) -> Tuple[str, int]:
    """Build and send (or preview) the daily Apply Queue digest email."""
    profile = load_json_config(profile_path)
    to_email = (profile.get("candidate", {}).get("email") or "").strip()
    if not to_email:
        raise ValueError("Missing candidate.email in config/profile.json")

    rows = select_digest_rows(csv_path, limit=limit)
    subject, plain_body, html_body = build_digest_content(rows)

    if dry_run:
        print(f"[DRY-RUN DIGEST] To: {to_email}")
        print(f"[DRY-RUN DIGEST] Subject: {subject}")
        print("-" * 72)
        print(plain_body)
        return subject, len(rows)

    service = build_gmail_service()
    msg = EmailMessage()
    msg["To"] = to_email
    msg["Subject"] = subject
    msg.set_content(plain_body)
    msg.add_alternative(html_body, subtype="html")
    raw_b64 = base64.urlsafe_b64encode(msg.as_bytes()).decode("ascii")
    res = service.users().messages().send(userId="me", body={"raw": raw_b64}).execute()
    msg_id = res.get("id", "")
    print(f"[DONE] Sent Daily Apply Queue digest -> {to_email} | roles={len(rows)} | message_id={msg_id}")
    return subject, len(rows)


def main() -> int:
    parser = argparse.ArgumentParser(description="Send daily Apply Queue digest email to yourself")
    parser.add_argument("--tracker", type=Path, default=TRACKER_CSV)
    parser.add_argument("--profile", type=Path, default=CONFIG_DIR / "profile.json")
    parser.add_argument("--limit", type=int, default=15, help="Max roles in digest (default: 15)")
    parser.add_argument("--dry-run", action="store_true", help="Print digest locally without sending")
    args = parser.parse_args()

    try:
        send_daily_digest(args.tracker, args.profile, limit=args.limit, dry_run=args.dry_run)
        return 0
    except Exception as exc:
        print(f"[ERROR] Digest failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())

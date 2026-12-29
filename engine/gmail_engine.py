"""Stage 5: Official Gmail API OAuth2 engine for drafts, live sends, and threaded follow-ups.

Supports:
  - mode='draft' (default): creates Gmail Drafts with tailored PDF attached
  - mode='send'           : sends live emails with tailored PDF attached
  - thread reply check    : detects if recipient replied before follow-up
  - clean MIME PDF attach : EmailMessage + rb bytes + single urlsafe_b64encode
"""

from __future__ import annotations

import base64
from email import message_from_bytes
from email.message import EmailMessage
from pathlib import Path
from typing import Dict, Optional, Tuple


SCOPES = [
    "https://www.googleapis.com/auth/gmail.compose",
    "https://www.googleapis.com/auth/gmail.modify",
    "https://www.googleapis.com/auth/gmail.readonly",
]

ROOT = Path(__file__).resolve().parent.parent
DEFAULT_CREDENTIALS = ROOT / "credentials.json"
DEFAULT_TOKEN = ROOT / "token.json"
ATTACHMENT_FILENAME = "Kaushik_Arora_Resume.pdf"


def build_gmail_service(
    credentials_path: Path = DEFAULT_CREDENTIALS,
    token_path: Path = DEFAULT_TOKEN,
):
    """Authenticate via OAuth2 Desktop flow and return Gmail API service."""
    try:
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow
        from googleapiclient.discovery import build
    except ImportError as exc:
        raise RuntimeError(
            "Google API packages missing. Run: pip install -r requirements.txt"
        ) from exc

    creds = None
    if token_path.exists():
        creds = Credentials.from_authorized_user_file(str(token_path), SCOPES)

    if not creds or not creds.valid:
        if creds and creds.expired and creds.refresh_token:
            creds.refresh(Request())
        else:
            if not credentials_path.exists():
                raise FileNotFoundError(
                    f"Missing {credentials_path}. Follow GMAIL_SETUP.md to create OAuth Desktop credentials."
                )
            flow = InstalledAppFlow.from_client_secrets_file(str(credentials_path), SCOPES)
            creds = flow.run_local_server(port=0)
        token_path.write_text(creds.to_json(), encoding="utf-8")

    return build("gmail", "v1", credentials=creds)


def _create_mime_message(
    to_email: str,
    subject: str,
    body: str,
    attachment_path: Optional[Path] = None,
    in_reply_to: str = "",
    references: str = "",
    attachment_filename: str = ATTACHMENT_FILENAME,
) -> EmailMessage:
    msg = EmailMessage()
    msg["To"] = to_email
    msg["Subject"] = subject
    if in_reply_to:
        msg["In-Reply-To"] = in_reply_to
    if references:
        msg["References"] = references
    msg.set_content(body)

    if attachment_path:
        if not attachment_path.exists():
            raise ValueError(f"Missing tailored PDF attachment: {attachment_path}")
        with attachment_path.open("rb") as fh:
            pdf_bytes = fh.read()
        if len(pdf_bytes) <= 5120:
            raise ValueError(f"Tailored PDF attachment too small ({len(pdf_bytes)} bytes): {attachment_path}")
        if not pdf_bytes.startswith(b"%PDF-"):
            raise ValueError(f"Invalid PDF header in attachment: {attachment_path}")

        msg.add_attachment(
            pdf_bytes,
            maintype="application",
            subtype="pdf",
            filename=attachment_filename,
        )
    return msg


def _encode_raw(msg: EmailMessage) -> str:
    return base64.urlsafe_b64encode(msg.as_bytes()).decode("ascii")


def verify_encoded_pdf_attachment(raw_b64: str, expected_bytes: bytes) -> Tuple[bool, str]:
    """Decode a base64url MIME message and verify %PDF- header + exact byte length."""
    decoded = base64.urlsafe_b64decode(raw_b64.encode("ascii"))
    parsed = message_from_bytes(decoded)
    for part in parsed.walk():
        if part.get_content_type() == "application/pdf":
            payload = part.get_payload(decode=True) or b""
            if not payload.startswith(b"%PDF-"):
                return False, "Decoded attachment missing %PDF- header"
            if len(payload) != len(expected_bytes):
                return False, f"Byte length mismatch: decoded={len(payload)} vs expected={len(expected_bytes)}"
            if payload != expected_bytes:
                return False, "Decoded PDF bytes differ from source file"
            return True, f"Verified PDF attachment ({len(payload)} bytes, valid %PDF- header)"
    return False, "No application/pdf part found in encoded MIME message"


def send_or_draft_email(
    service,
    to_email: str,
    subject: str,
    body: str,
    attachment_path: Optional[Path] = None,
    mode: str = "draft",
    thread_id: str = "",
    in_reply_to: str = "",
    references: str = "",
) -> Tuple[str, str]:
    """Create a Gmail Draft or send immediately. Returns (thread_id, message_id)."""
    mime_msg = _create_mime_message(
        to_email=to_email,
        subject=subject,
        body=body,
        attachment_path=attachment_path,
        in_reply_to=in_reply_to,
        references=references,
    )
    raw_b64 = _encode_raw(mime_msg)
    if attachment_path:
        ok, msg = verify_encoded_pdf_attachment(raw_b64, attachment_path.read_bytes())
        if not ok:
            raise ValueError(f"MIME PDF verification failed: {msg}")

    message_payload: Dict = {"raw": raw_b64}
    if thread_id:
        message_payload["threadId"] = thread_id

    if mode == "send":
        result = service.users().messages().send(userId="me", body=message_payload).execute()
        return result.get("threadId", thread_id), result.get("id", "")
    elif mode == "draft":
        draft = (
            service.users()
            .drafts()
            .create(userId="me", body={"message": message_payload})
            .execute()
        )
        msg_meta = draft.get("message", {})
        return msg_meta.get("threadId", thread_id), msg_meta.get("id", draft.get("id", ""))
    else:
        raise ValueError(f"Unsupported mode: {mode} (use 'draft' or 'send')")


def get_thread_status(service, thread_id: str, my_email: str = "") -> Tuple[bool, str, str]:
    """Inspect a Gmail thread.

    Returns (recipient_replied, last_rfc_message_id, references_header).
    """
    if not thread_id:
        return False, "", ""

    thread = service.users().threads().get(userId="me", id=thread_id, format="metadata").execute()
    messages = thread.get("messages", [])
    if not messages:
        return False, "", ""

    my_low = (my_email or "").lower().strip()
    replied = False
    ref_ids = []
    last_msg_id = ""

    for msg in messages:
        headers = {h["name"].lower(): h["value"] for h in msg.get("payload", {}).get("headers", [])}
        rfc_id = headers.get("message-id", "").strip()
        if rfc_id:
            ref_ids.append(rfc_id)
            last_msg_id = rfc_id
        from_hdr = headers.get("from", "").lower()
        labels = msg.get("labelIds", [])
        if "SENT" not in labels and (not my_low or my_low not in from_hdr):
            replied = True

    return replied, last_msg_id, " ".join(ref_ids)

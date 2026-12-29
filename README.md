# Job-Hunting Engine

A deterministic, local-first Python pipeline that discovers fresh entry-level tech roles (**SDE**, **Data Analyst**, **Business Analyst**, **Product Manager**), scores them with zero LLM calls, compiles strictly 1-page tailored LaTeX resumes via Tectonic, and drafts/sends staggered Gmail outreach with threaded follow-ups and a daily 8:00 AM IST cloud digest.

Built to eliminate copy-paste drudgery while keeping a human in the loop for quality, privacy, and zero hallucinated claims.

## Architecture

```mermaid
flowchart LR
    A[ATS APIs<br/>Greenhouse / Lever / Ashby] --> C[ingest.py<br/>Dedup + Filter]
    B[RSS & Remotive<br/>+ GitHub Repo Sync] --> C
    C --> D[match.py<br/>Deterministic 0-100 Scorer]
    D --> E[prepare.py<br/>3-Project LaTeX Tailor]
    E --> F[pdf_compiler.py<br/>Tectonic + pypdf 1-Page Gate]
    F --> G[enrich.py<br/>JD Emails / Hunter.io / LinkedIn Queue]
    G --> H[run_daily.py<br/>Gmail Drafts/Sends + 14d Cooldown]
    H --> I[followup.py<br/>5-Day Same-Thread Follow-Up]
    H --> J[digest_sender.py<br/>Daily 8AM Apply Queue Email]
    K[GitHub Actions Cron<br/>02:30 UTC / 8:00 AM IST] -.-> C
```

## Engineering Highlights

- **Zero-LLM Deterministic Scoring (`engine/jd_matcher.py`):** Weighted 0–100 score across skill overlap (45%), role-track fit (25%), entry-level/intern fit (20%), and location (10%), plus explicit penalties for mismatched primary title languages (`Go`, `Ruby`, `Rust`, etc.) and mid/senior levels (`SDE 2/3`, `II/III`, `Intermediate`, `Senior`, non-PM `Manager`).
- **Strictly 1-Page ATS PDF Gate (`engine/resume_tailor.py` + `engine/pdf_compiler.py`):** Selects strictly 3 unique projects (enforced by Python assertion), removes duplicate/banned terms, compiles via Tectonic using a clean single-column Jake's Resume template, and verifies `len(PdfReader(pdf).pages) == 1` via `pypdf` before promoting to `READY_TO_SEND`.
- **Deliverability & Safety Guards (`run_daily.py` + `engine/gmail_engine.py`):** Random 120–300s send jitter, 14-day per-recipient cooldown (prioritizing intern/fresher roles when one email covers multiple roles), byte-verified `%PDF-` MIME roundtrip checks, and safe `--mode draft` default.
- **Threaded 5-Day Follow-Ups (`followup.py`):** Checks `gmail_thread_id` for replies (`REPLIED` skipped automatically), then drafts/sends a polite follow-up in the exact same thread (`In-Reply-To`, `References`).
- **Daily Cloud Runner (`.github/workflows/daily_8am.yml`):** Runs automatically at **8:00 AM IST** on GitHub Actions even when your laptop is shut down, sending a single **Daily Apply Queue** HTML/text digest email with direct clickable application form URLs and matched PDF filenames.

## Repository Structure

```text
job-hunter-engine/
├── .github/workflows/daily_8am.yml  # 8:00 AM IST cloud cron + manual dispatch
├── config/
│   ├── profile.example.json         # Copy to config/profile.json (gitignored)
│   ├── targets.json                 # Role tracks, seniority & location filters
│   ├── feeds.json                   # Public RSS & JSON job feeds
│   ├── startup_boards.json          # Active Greenhouse / Lever / Ashby boards
│   └── blacklist.json               # Company & keyword exclusions
├── scrapers/
│   ├── models.py                    # JobRecord schema & deterministic dedup keys
│   ├── storage.py                   # CSV read/dedup/auto-migration
│   ├── feed_fetcher.py              # RSS + Remotive API fetchers
│   ├── india_sources.py             # Greenhouse / Lever / Ashby + portal links
│   ├── manual_parser.py             # Pasted JD text / single URL parser
│   └── sync_github.py               # Public GitHub repo sync into profile & .tex
├── engine/
│   ├── jd_matcher.py                # Deterministic 0-100 JD scorer
│   ├── resume_tailor.py             # Marker-based LaTeX tailor + assertions
│   ├── pdf_compiler.py              # Tectonic/pdflatex + strict pypdf 1-page gate
│   ├── outreach_drafter.py          # Formal email & LinkedIn note generator
│   ├── contact_finder.py            # JD email scan, Hunter.io & LinkedIn queue
│   ├── gmail_engine.py              # OAuth2 Gmail drafts/sends/thread checks
│   └── digest_sender.py             # Daily Apply Queue HTML/text digest
├── ingest.py / match.py / prepare.py / enrich.py / run_daily.py / followup.py
├── master_resume.example.tex        # Copy to master_resume.tex (gitignored)
├── setup_scheduler.ps1              # Optional Windows 8AM Task Scheduler setup
├── GMAIL_SETUP.md                   # 5-step Gmail API OAuth2 setup
├── CLOUD_SETUP.md                   # Private GitHub Actions 8AM setup
├── requirements.txt
└── LICENSE
```

## Quickstart

```powershell
# 1. Install dependencies
pip install -r requirements.txt

# 2. Copy sanitized templates to private local files
Copy-Item config/profile.example.json config/profile.json
Copy-Item master_resume.example.tex master_resume.tex

# 3. Run locally (dry-run — zero emails sent)
python ingest.py --all
python match.py --top 10
python prepare.py
python enrich.py
python engine/digest_sender.py --dry-run
python run_daily.py --skip-ingest --mode draft --limit 15 --send-digest
```

## Privacy & License

- **Never commit** `credentials.json`, `token.json`, `config/profile.json`, `master_resume.tex`, compiled PDFs, or `data/jobs_tracker.csv` to a public repository. Run live automation from a **private** repo (see [CLOUD_SETUP.md](CLOUD_SETUP.md)).
- Licensed under the [MIT License](LICENSE).

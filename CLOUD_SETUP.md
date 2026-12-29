# Cloud 8:00 AM IST Setup (Private GitHub Actions Repo)

Run the entire Job-Hunting Engine every morning at **8:00 AM IST (`02:30 UTC`)** even when your laptop is shut down — free on GitHub Actions.

> **Important:** Always host your live automation (with `config/profile.json`, `master_resume.tex`, and `data/jobs_tracker.csv`) in a **PRIVATE** repository (e.g., `job-hunter-cloud`). Keep `job-hunter-engine` public **only** as a sanitized portfolio template.

## Step 1: Encode `credentials.json` & `token.json` as Base64 (PowerShell)

Run these one-liners inside the folder containing `credentials.json` and `token.json`:

```powershell
# Copy Base64 of credentials.json straight to your clipboard
[Convert]::ToBase64String([IO.File]::ReadAllBytes("credentials.json")) | Set-Clipboard

# Copy Base64 of token.json straight to your clipboard
[Convert]::ToBase64String([IO.File]::ReadAllBytes("token.json")) | Set-Clipboard
```

*(Or print to terminal if you prefer copying manually:)*
```powershell
[Convert]::ToBase64String([IO.File]::ReadAllBytes("credentials.json"))
[Convert]::ToBase64String([IO.File]::ReadAllBytes("token.json"))
```

## Step 2: Add GitHub Repository Secrets

In your **private** repo → **Settings → Secrets and variables → Actions → New repository secret**:

| Secret Name | Value |
|---|---|
| `GMAIL_CREDENTIALS_B64` | Base64 output of `credentials.json` (required) |
| `GMAIL_TOKEN_B64` | Base64 output of `token.json` (required) |
| `HUNTER_API_KEY` | Optional Hunter.io free API key for auto-finding recruiter emails |
| `GH_SYNC_TOKEN` | Optional GitHub PAT if you want higher rate limits for repo sync |

## Step 3: Push Your Private Cloud Repo

Inside `job-hunter-cloud` (private):
1. Ensure `.github/workflows/daily_8am.yml`, `config/profile.json`, `master_resume.tex`, and `data/jobs_tracker.csv` are committed (never commit `credentials.json` or `token.json`).
2. Go to **Actions → Daily 8AM Job Hunter → Run workflow**, choose `draft` mode first, and trigger a manual test run.
3. Verify:
   - Tectonic installs and compiles strictly 1-page PDFs.
   - You receive the **Daily Apply Queue** digest email in your Gmail inbox.
   - `data/jobs_tracker.csv` and `data/find_contacts_today.md` update cleanly in the repo.
4. Once comfortable with drafts, trigger `workflow_dispatch` with `send` mode (or change default `'draft'` in `.github/workflows/daily_8am.yml` to `'send'`).

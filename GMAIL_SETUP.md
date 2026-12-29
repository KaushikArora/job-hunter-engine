# Gmail API OAuth2 Setup (5 Steps)

This engine uses Google's official Gmail API with OAuth2 Desktop credentials. Your password is never stored, and `credentials.json` / `token.json` stay strictly on your local machine.

1. **Create a Google Cloud Project**
   - Go to https://console.cloud.google.com/ and create a new project (e.g., `job-hunter-engine`).

2. **Enable the Gmail API**
   - Open **APIs & Services → Library**, search for **Gmail API**, and click **Enable**.

3. **Configure the OAuth Consent Screen**
   - Open **APIs & Services → OAuth consent screen**.
   - Choose **External**, fill in your app name (`Job Hunter Engine`) and your email address.
   - Under **Test users**, add your own Gmail address (`your.email@gmail.com`).

4. **Create OAuth Desktop Credentials**
   - Open **APIs & Services → Credentials → Create Credentials → OAuth client ID**.
   - Application type: **Desktop app**.
   - Download the JSON file, rename it to `credentials.json`, and place it in the root folder of this workspace (`job-hunter-engine/credentials.json`).

5. **Run Your First Authorization**
   ```powershell
   python run_daily.py --mode draft --limit 1
   ```
   - A browser window will open once to approve access and save `token.json` locally.
   - Keep both `credentials.json` and `token.json` private (never commit them to Git).

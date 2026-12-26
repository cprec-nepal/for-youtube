"""ONE-TIME SETUP — run this on your own computer, not in GitHub Actions.

1. In Google Cloud Console (console.cloud.google.com):
   - create a project
   - enable "YouTube Data API v3"
   - create OAuth 2.0 credentials (type: Desktop app)
   - download the JSON and save it as client_secret.json next to this script
2. Make sure your YouTube channel is phone-verified (youtube.com/verify)
3. Run:  python scripts/setup_youtube_auth.py
4. Paste the printed values into GitHub → Settings → Secrets and variables → Actions
   as YOUTUBE_CLIENT_ID, YOUTUBE_CLIENT_SECRET, YOUTUBE_REFRESH_TOKEN
   (or into a local .env file for testing).
"""
from __future__ import annotations

import json
from pathlib import Path

from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = ["https://www.googleapis.com/auth/youtube"]
HERE = Path(__file__).resolve().parent


def main() -> None:
    secret = HERE / "client_secret.json"
    if not secret.exists():
        raise SystemExit(
            "client_secret.json not found. Download it from Google Cloud Console "
            "> APIs & Services > Credentials > OAuth 2.0 Client IDs (Desktop app)."
        )
    flow = InstalledAppFlow.from_client_secrets_file(str(secret), SCOPES)
    creds = flow.run_local_server(port=8080)
    data = json.loads(secret.read_text())
    client_id = data.get("installed", data.get("web", {})).get("client_id", "")
    print("\n=== Add these as GitHub Secrets (or to .env) ===")
    print(f"YOUTUBE_CLIENT_ID={client_id}")
    print(f"YOUTUBE_CLIENT_SECRET={data.get('installed', data.get('web', {})).get('client_secret', '')}")
    print(f"YOUTUBE_REFRESH_TOKEN={creds.refresh_token}")


if __name__ == "__main__":
    main()

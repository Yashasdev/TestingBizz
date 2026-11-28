"""Run once on your own computer to get YT_REFRESH_TOKEN.

1. In Google Cloud Console, create a project, enable "YouTube Data API v3" and
   "YouTube Analytics API", and create an OAuth client of type "Desktop app".
2. Download its JSON as client_secret.json next to this script.
3. pip install google-auth-oauthlib && python scripts/get_youtube_token.py
4. Sign in with the channel's Google account. Copy the three printed values into
   GitHub: Settings > Secrets and variables > Actions > New repository secret.
"""
import json
from pathlib import Path

from google_auth_oauthlib.flow import InstalledAppFlow

SCOPES = [
    "https://www.googleapis.com/auth/youtube.upload",
    "https://www.googleapis.com/auth/youtube.readonly",
    "https://www.googleapis.com/auth/yt-analytics.readonly",
]

secret = Path(__file__).with_name("client_secret.json")
flow = InstalledAppFlow.from_client_secrets_file(str(secret), SCOPES)
creds = flow.run_local_server(port=0, prompt="consent", access_type="offline")
info = json.loads(secret.read_text())
client = info.get("installed") or info.get("web")
print("\nYT_CLIENT_ID     =", client["client_id"])
print("YT_CLIENT_SECRET =", client["client_secret"])
print("YT_REFRESH_TOKEN =", creds.refresh_token)

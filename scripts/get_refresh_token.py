"""
One-time helper to generate a PERMANENT Google OAuth2 Refresh Token for Blogger API v3.

IMPORTANT (for permanent non-expiring Refresh Token):
  1. In Google Cloud Console -> APIs & Services -> OAuth consent screen:
     Set Publishing status to "In production" (NOT "Testing", because Testing tokens expire in 7 days!).
  2. You do NOT need your friend's Gmail password:
     Have your friend invite YOUR Google account as an Author/Admin in
     Blogger -> Settings -> Permissions -> Invite more authors.
  3. Download your OAuth Desktop App JSON as `client_secret.json` in the project root
     (or set BLOGGER_CLIENT_ID and BLOGGER_CLIENT_SECRET in `.env`), then run:
         python scripts/get_refresh_token.py
"""

import os
import sys
from pathlib import Path
from dotenv import load_dotenv
from google_auth_oauthlib.flow import InstalledAppFlow
from googleapiclient.discovery import build

ROOT = Path(__file__).resolve().parent.parent
load_dotenv(ROOT / ".env")

SCOPES = ["https://www.googleapis.com/auth/blogger"]
BLOG_ID = os.getenv("BLOGGER_BLOG_ID", "5408196013254130594").strip()


def main() -> None:
    client_secret_file = ROOT / "client_secret.json"
    client_id = os.getenv("BLOGGER_CLIENT_ID", "").strip()
    client_secret = os.getenv("BLOGGER_CLIENT_SECRET", "").strip()

    if client_secret_file.exists():
        flow = InstalledAppFlow.from_client_secrets_file(str(client_secret_file), SCOPES)
    elif client_id and client_secret:
        client_config = {
            "installed": {
                "client_id": client_id,
                "client_secret": client_secret,
                "auth_uri": "https://accounts.google.com/o/oauth2/auth",
                "token_uri": "https://oauth2.googleapis.com/token",
                "redirect_uris": ["http://localhost"],
            }
        }
        flow = InstalledAppFlow.from_client_config(client_config, SCOPES)
    else:
        print("ERROR: Place `client_secret.json` in the project root OR set BLOGGER_CLIENT_ID & BLOGGER_CLIENT_SECRET in `.env`.")
        sys.exit(1)

    print("Opening browser for Google OAuth2 consent...")
    print("TIP: If Google says 'Google hasn't verified this app', click 'Advanced' -> 'Go to ... (unsafe)'.")
    creds = flow.run_local_server(
        port=0,
        access_type="offline",
        prompt="consent",
    )

    if not creds.refresh_token:
        print("ERROR: No refresh_token returned. Revoke app access at https://myaccount.google.com/permissions and retry.")
        sys.exit(1)

    print("\n" + "=" * 72)
    print("SUCCESS! Save these 4 values in GitHub -> Settings -> Secrets -> Actions:")
    print("=" * 72)
    print(f"BLOGGER_BLOG_ID       = {BLOG_ID}")
    print(f"BLOGGER_CLIENT_ID     = {creds.client_id}")
    print(f"BLOGGER_CLIENT_SECRET = {creds.client_secret}")
    print(f"BLOGGER_REFRESH_TOKEN = {creds.refresh_token}")
    print("=" * 72)

    # Verify access to target blog
    try:
        service = build("blogger", "v3", credentials=creds, cache_discovery=False)
        blog = service.blogs().get(blogId=BLOG_ID).execute()
        print(f"\nVerified access to blog: {blog.get('name')} ({blog.get('url')})")
    except Exception as exc:
        print(f"\nWARNING: Token obtained, but could not verify blog {BLOG_ID}: {exc}")
        print("Make sure this Google account is invited as Author/Admin on the Blogger blog.")


if __name__ == "__main__":
    main()

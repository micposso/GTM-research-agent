"""Interactive setup and unattended refresh for Google report export."""

import json
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile

from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import InstalledAppFlow

from .settings import google_directory


SCOPE = "https://www.googleapis.com/auth/drive.file"


def save(directory: Path, credentials: Credentials) -> None:
    if not credentials.refresh_token or not credentials.valid:
        raise ValueError("Missing offline access.")
    with NamedTemporaryFile(dir=directory, delete=False) as stream:
        temp = Path(stream.name)
    try:
        temp.write_text(credentials.to_json(), encoding="utf-8")
        temp.replace(directory / "token.json")
    finally:
        temp.unlink(missing_ok=True)


def cached_token(directory: Path) -> str:
    try:
        credentials = Credentials.from_authorized_user_file(str(directory / "token.json"))
        if set(credentials.scopes or []) != {SCOPE}:
            raise ValueError("Unexpected account permissions.")
        if not credentials.valid:
            credentials.refresh(Request())
            save(directory, credentials)
        return credentials.token
    except Exception:
        raise ValueError("Google authorization unavailable. Run uv run google-login.") from None


def main() -> int:
    directory = google_directory()
    directory.mkdir(mode=0o700, exist_ok=True)
    try:
        config = json.loads((directory / "client.json").read_text(encoding="utf-8-sig"))
        client = config["installed"]
        if (client["auth_uri"] != "https://accounts.google.com/o/oauth2/auth"
                or client["token_uri"] != "https://oauth2.googleapis.com/token"):
            raise ValueError("Unexpected OAuth endpoints.")
        flow = InstalledAppFlow.from_client_config(
            {"installed": client}, [SCOPE], autogenerate_code_verifier=True
        )
    except (OSError, ValueError, KeyError, TypeError):
        print("Save a Google Desktop app OAuth client as .google/client.json. "
              "See the Google sign-in section in README.md.", file=sys.stderr)
        return 1
    print("Complete Google sign-in in the browser within five minutes.", flush=True)
    try:
        credentials = flow.run_local_server(
            host="127.0.0.1", port=0, timeout_seconds=300, prompt="consent",
            access_type="offline", authorization_prompt_message=None,
            success_message="Google response received. Return to the terminal to confirm sign-in.",
        )
        save(directory, credentials)
    except Exception:
        print("Google sign-in failed. Check consent, test users and local file access. "
              "Retry with uv run google-login.", file=sys.stderr)
        return 1
    print("Google sign-in saved. No report was uploaded.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

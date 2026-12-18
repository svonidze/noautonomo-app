"""One-time desktop consent for a separate, operator-provided Google Tasks client."""

from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

SCOPE = "https://www.googleapis.com/auth/tasks"


def authorize(client: Path, token: Path) -> None:
    from google_auth_oauthlib.flow import InstalledAppFlow

    if not token.is_absolute() or token.exists() or token.is_symlink():
        raise ValueError("Use a new absolute token path")
    repo = Path(__file__).resolve().parents[2]
    if token.resolve().is_relative_to(repo) or client.resolve().is_relative_to(repo):
        raise ValueError("Use private paths outside the checkout")
    token.parent.mkdir(parents=True, exist_ok=True, mode=0o700)
    if token.parent.stat().st_mode & 0o077:
        raise ValueError("Use a private token directory")
    config = json.loads(client.read_text())
    installed = config.get("installed", {})
    if (
        installed.get("auth_uri") != "https://accounts.google.com/o/oauth2/auth"
        or installed.get("token_uri") != "https://oauth2.googleapis.com/token"
    ):
        raise ValueError("Use an official Google desktop client")
    flow = InstalledAppFlow.from_client_config(config, scopes=[SCOPE], autogenerate_code_verifier=True)
    creds = flow.run_local_server(
        host="127.0.0.1",
        port=0,
        open_browser=True,
        prompt="consent",
        access_type="offline",
        authorization_prompt_message="Approve Google Tasks in your browser.",
        timeout_seconds=300,
    )
    if not creds.refresh_token or set(creds.granted_scopes or creds.scopes or []) != {SCOPE}:
        raise ValueError("Dedicated offline Tasks access was not granted")
    with os.fdopen(os.open(token, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "w") as out:
        json.dump(
            {
                "refresh_token": creds.refresh_token,
                "client_id": creds.client_id,
                "client_secret": creds.client_secret,
                "scopes": [SCOPE],
            },
            out,
        )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--client-secret", type=Path, required=True)
    parser.add_argument("--token-out", type=Path, required=True)
    args = parser.parse_args()
    try:
        authorize(args.client_secret, args.token_out)
    except Exception:  # noqa: BLE001 - never echo authorization URLs or sensitive errors
        raise SystemExit(
            "Authorization failed. Check the client type, access and private output path."
        ) from None

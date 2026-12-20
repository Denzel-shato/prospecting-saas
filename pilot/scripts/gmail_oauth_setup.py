#!/usr/bin/env python3
"""Local one-user Gmail OAuth bootstrap. Stores secrets only in pilot/.env (git-ignored)."""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import secrets
import stat
import ssl
import sys
import threading
import webbrowser
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qs, urlencode
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from vm1.google_tls import google_context

SCOPE = "https://www.googleapis.com/auth/gmail.send"
REDIRECT_URI = "http://127.0.0.1:8765/"
TOKEN_URL = "https://oauth2.googleapis.com/token"
EXPECTED_ACCOUNT = "denzelshato.business@gmail.com"


def read_installed_client(path: Path) -> tuple[str, str]:
    data = json.loads(path.read_text(encoding="utf-8"))
    client = data.get("installed") or data.get("web")
    if not client:
        raise SystemExit("OAuth JSON must contain an installed or web client.")
    client_id = client.get("client_id")
    if not client_id:
        raise SystemExit("OAuth JSON is missing client_id.")
    redirects = client.get("redirect_uris") or []
    if redirects and REDIRECT_URI not in redirects and not any(x.startswith("http://localhost") for x in redirects):
        raise SystemExit("This client JSON does not allow a loopback redirect URI.")
    return client_id, client.get("auth_uri", "https://accounts.google.com/o/oauth2/v2/auth")


def write_env(path: Path, values: dict[str, str]) -> None:
    existing = {}
    if path.exists():
        for line in path.read_text(encoding="utf-8").splitlines():
            if "=" in line and not line.lstrip().startswith("#"):
                key, value = line.split("=", 1)
                existing[key] = value
    existing.update(values)
    content = "\n".join(f"{key}={value}" for key, value in existing.items()) + "\n"
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, stat.S_IRUSR | stat.S_IWUSR)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(content)
    os.chmod(path, stat.S_IRUSR | stat.S_IWUSR)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--client-json", required=True, help="OAuth Desktop app JSON downloaded from Google Cloud")
    parser.add_argument("--env", default=str(Path(__file__).resolve().parents[1] / ".env"))
    parser.add_argument("--sync-secret", action="store_true",
                        help="Update only the matching Desktop client secret without signing in")
    args = parser.parse_args()
    client_id, auth_uri = read_installed_client(Path(args.client_json))
    client_secret = json.loads(Path(args.client_json).read_text(encoding="utf-8")).get("installed", {}).get("client_secret", "")
    if args.sync_secret:
        path = Path(args.env).resolve()
        lines = path.read_text(encoding="utf-8").splitlines()
        if (not client_secret or any(c in client_secret for c in "\r\n")
                or [x for x in lines if x.startswith("GMAIL_CLIENT_ID=")] != ["GMAIL_CLIENT_ID=" + client_id]):
            raise SystemExit("Matching installed OAuth client and secret required.")
        import tempfile
        lines = [x for x in lines if not x.startswith("GMAIL_CLIENT_SECRET=")]
        with tempfile.NamedTemporaryFile("w", dir=path.parent, delete=False, encoding="utf-8") as tmp:
            tmp.write("\n".join(lines + ["GMAIL_CLIENT_SECRET=" + client_secret]) + "\n")
        os.replace(tmp.name, path)
        print("Desktop secret updated. No authorization or email sent.")
        return 0
    state = secrets.token_urlsafe(24)
    code_verifier = secrets.token_urlsafe(64)
    code_challenge = base64.urlsafe_b64encode(
        hashlib.sha256(code_verifier.encode("ascii")).digest()
    ).decode("ascii").rstrip("=")
    result = {"code": None, "error": None}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            from urllib.parse import urlsplit
            params = parse_qs(urlsplit(self.path).query)
            if params.get("state", [""])[0] != state:
                result["error"] = "OAuth state mismatch."
            elif params.get("error"):
                result["error"] = params["error"][0]
            else:
                result["code"] = params.get("code", [None])[0]
            self.send_response(200 if result["code"] else 400)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(
                b"<h2>Gmail connection received.</h2><p>You can close this tab and return to the terminal.</p>"
                if result["code"] else
                b"<h2>Gmail connection was not completed.</h2><p>Return to the terminal for details.</p>"
            )

        def log_message(self, *_):
            return

    server = HTTPServer(("127.0.0.1", 8765), Handler)
    server.timeout = 300
    query = urlencode({
        "client_id": client_id, "redirect_uri": REDIRECT_URI,
        "response_type": "code", "scope": SCOPE,
        "access_type": "offline", "prompt": "consent",
        "include_granted_scopes": "true", "state": state,
        "login_hint": EXPECTED_ACCOUNT,
        "code_challenge": code_challenge, "code_challenge_method": "S256",
    })
    url = auth_uri + ("&" if "?" in auth_uri else "?") + query
    print("A browser will open. Sign in as", EXPECTED_ACCOUNT,
          "and grant permission to send email. No mailbox-reading permission is requested.")
    webbrowser.open(url)
    while not result["code"] and not result["error"]:
        server.handle_request()
    server.server_close()
    if result["error"] or not result["code"]:
        raise SystemExit("OAuth was not completed: " + str(result["error"] or "no authorization code"))
    payload = urlencode({
        "code": result["code"], "client_id": client_id,
        **({"client_secret": client_secret} if client_secret else {}),
        "code_verifier": code_verifier, "redirect_uri": REDIRECT_URI,
        "grant_type": "authorization_code",
    }).encode()
    request = Request(TOKEN_URL, data=payload,
                      headers={"Content-Type": "application/x-www-form-urlencoded"})
    try:
        with urlopen(request, timeout=30, context=google_context()) as response:
            tokens = json.loads(response.read().decode())
    except HTTPError as exc:
        raise SystemExit(f"Google token exchange failed (HTTP {exc.code}); no credentials were written.") from exc
    except (URLError, TimeoutError, ValueError) as exc:
        if isinstance(getattr(exc, "reason", None), ssl.SSLCertVerificationError):
            raise SystemExit("TLS certificate verification failed. Install certifi in a virtual environment and set SSL_CERT_FILE; do not disable verification.") from exc
        raise SystemExit("Google token exchange failed; no credentials were written.") from exc
    refresh = tokens.get("refresh_token")
    if not refresh:
        raise SystemExit("Google returned no refresh token. Revoke the test grant and repeat consent.")
    env_path = Path(args.env).resolve()
    write_env(env_path, {
        "GMAIL_CLIENT_ID": client_id,
        "GMAIL_CLIENT_SECRET": client_secret,
        "GMAIL_REFRESH_TOKEN": refresh,
        "GMAIL_SENDER_EMAIL": EXPECTED_ACCOUNT,
        "GMAIL_REPLY_TO": "hello@denzelshato.com",
        "GMAIL_DAILY_LIMIT": "10",
        "GMAIL_PER_RUN_LIMIT": "5",
    })
    print("OAuth connected. Credentials saved to", env_path)
    print("Protect this file. Never commit it, upload it, or paste its contents into chat.")
    print("Sending remains disabled until a separate approved-send command is deliberately run.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

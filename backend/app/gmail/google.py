"""Installed-app OAuth and a fixed-origin Gmail REST client."""

from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from threading import Lock, Thread
from urllib.parse import parse_qs, urlsplit
import json
import os
import secrets
import tempfile
import time

import httpx
from google.auth.transport.requests import Request
from google.oauth2.credentials import Credentials
from google_auth_oauthlib.flow import Flow

READ = "https://www.googleapis.com/auth/gmail.readonly"
SEND = "https://www.googleapis.com/auth/gmail.send"
BASE = "https://gmail.googleapis.com/gmail/v1/users/me"


class Google:
    def __init__(self, directory):
        self.directory = Path(directory) / "gmail"
        self.directory.mkdir(mode=0o700, exist_ok=True)
        if self.directory.is_symlink() or self.directory.stat().st_mode & 0o077:
            raise RuntimeError("Gmail directory must be private")
        self.lock = Lock()
        self.pending = None
        self.error = None

    def read(self, name):
        p = self.directory / name
        if p.is_symlink() or p.stat().st_mode & 0o077:
            raise ValueError("Private credential file required")
        return json.loads(p.read_text())

    def save(self, data):
        with tempfile.NamedTemporaryFile(
            mode="w", dir=self.directory, delete=False
        ) as f:
            json.dump(data, f)
        os.replace(f.name, self.directory / "token.json")

    def status(self):
        with self.lock:
            try:
                info = self.read("token.json")
            except FileNotFoundError:
                info = {}
            return dict(
                configured=(self.directory / "client.json").is_file(),
                account=info.get("account"),
                sending=SEND in info.get("scopes", []),
                pending=bool(self.pending),
                error=self.error,
            )

    def begin(self, send):
        with self.lock:
            expected_account = self.read("token.json")["account"] if send else None
            config = self.read("client.json")["installed"]
            # Trust only Google's endpoints, including when the owner imports a client file.
            config = {k: config[k] for k in ("client_id", "client_secret")}
            config.update(
                auth_uri="https://accounts.google.com/o/oauth2/auth",
                token_uri="https://oauth2.googleapis.com/token",
            )
            flow = Flow.from_client_config(
                {"installed": config},
                scopes=[READ, SEND] if send else [READ],
                autogenerate_code_verifier=True,
            )
            owner = self

            class Callback(BaseHTTPRequestHandler):
                timeout = 3

                def log_message(self, *args):
                    pass

                def do_GET(self):
                    parts = urlsplit(self.path)
                    query = parse_qs(parts.query)
                    valid = parts.path == "/callback" and secrets.compare_digest(
                        query.get("state", [""])[0].encode(), state.encode()
                    )
                    if not valid:
                        self.send_error(400)
                        return
                    self.server.result = query.get("code", [""])[0]
                    self.send_response(200)
                    self.send_header("Cache-Control", "no-store")
                    self.send_header("Referrer-Policy", "no-referrer")
                    self.end_headers()
                    self.wfile.write(
                        b"Return to JobAgent to check authorization status."
                    )

            server = HTTPServer(("127.0.0.1", 0), Callback)
            server.timeout = 1
            flow.redirect_uri = f"http://127.0.0.1:{server.server_port}/callback"
            url, state = flow.authorization_url(access_type="offline", prompt="consent")
            self.pending = state
            self.error = None

        def authorize():
            try:
                deadline = time.monotonic() + 180
                with server:
                    while (
                        not hasattr(server, "result")
                        and time.monotonic() < deadline
                        and owner.pending == state
                    ):
                        server.handle_request()
                if not getattr(server, "result", None):
                    raise ValueError
                flow.fetch_token(code=server.result, timeout=15)
                creds = flow.credentials
                scopes = set(creds.granted_scopes or creds.scopes or [])
                if (
                    not creds.refresh_token
                    or READ not in scopes
                    or (send and SEND not in scopes)
                ):
                    raise ValueError
                account = owner.call(creds.token, "GET", "/profile")["emailAddress"]
                if expected_account and account.casefold() != expected_account.casefold():
                    raise ValueError
                with owner.lock:
                    if owner.pending == state:
                        info = json.loads(creds.to_json())
                        info.update(account=account, scopes=[READ, SEND] if send else [READ])
                        owner.save(info)
            except Exception:
                with owner.lock:
                    if owner.pending == state:
                        owner.error = (
                            "Authorization expired, declined or failed. Connect again."
                        )
            finally:
                with owner.lock:
                    if owner.pending == state:
                        owner.pending = None

        Thread(target=authorize, daemon=True).start()
        return url

    def disconnect(self):
        with self.lock:
            self.pending = None
            self.error = None
            (self.directory / "token.json").unlink(missing_ok=True)

    def access(self, send=False):
        with self.lock:
            info = self.read("token.json")
            if send and SEND not in info["scopes"]:
                raise PermissionError
            creds = Credentials.from_authorized_user_info(info)
            if not creds.valid:
                creds.refresh(Request())
                self.save(
                    json.loads(creds.to_json())
                    | {"account": info["account"], "scopes": info["scopes"]}
                )
            return info["account"], creds.token

    def call(self, token, method, path, **kwargs):
        with httpx.Client(timeout=12, trust_env=False) as client:
            result = client.request(
                method,
                BASE + path,
                headers={"Authorization": "Bearer " + token},
                **kwargs,
            )
            result.raise_for_status()
            return result.json()

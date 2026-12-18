"""Private, single-list Google Tasks transport. Never log response bodies or tokens."""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from urllib.parse import quote, urlsplit

from google.auth.exceptions import RefreshError, TransportError
from google.auth.transport.requests import AuthorizedSession
from google.oauth2.credentials import Credentials
from requests.exceptions import RequestException

SCOPE = "https://www.googleapis.com/auth/tasks"
API = "https://tasks.googleapis.com/tasks/v1"
CONFIG = Path.home() / ".config/autonomo-tax/google-tasks.json"


class SyncError(Exception):
    """Only sanitized codes cross the service boundary."""


def private_json(path):
    try:
        if (
            path.is_symlink()
            or not path.is_file()
            or path.stat().st_uid != os.getuid()
            or path.stat().st_mode & 0o077
        ):
            raise SyncError("configuration")
        value = json.loads(path.read_text())
        if not isinstance(value, dict):
            raise SyncError("configuration")
        return value
    except (OSError, ValueError) as exc:
        raise SyncError("configuration") from exc


@dataclass(frozen=True)
class Config:
    list_id: str
    list_name: str
    base_url: str
    start: str
    token: Path
    bindings: dict[str, str]
    enabled: bool


def configuration(app):
    if app.config.public_demo or not CONFIG.exists():
        return None
    data = private_json(CONFIG)
    try:
        db = Path(data["database"])
        if not db.is_absolute() or db.resolve() != app.config.database.resolve():
            return None
        base = data["base_url"].rstrip("/")
        url = urlsplit(base)
        token = Path(data["token"])
        start = datetime.fromisoformat(data["start"])
        bindings = data.get("bindings", {})
        if (
            url.scheme != "https"
            or not url.hostname
            or url.username
            or url.password
            or url.path
            or url.query
            or url.fragment
            or not token.is_absolute()
            or start.tzinfo is None
            or not re.fullmatch(r"[a-zA-Z0-9_-]+", data["list_id"])
            or not isinstance(data["list_name"], str)
            or not data["list_name"].strip()
            or not isinstance(bindings, dict)
            or not all(isinstance(k, str) and isinstance(v, str) and v for k, v in bindings.items())
            or len(set(bindings.values())) != len(bindings)
        ):
            raise SyncError("configuration")
        return Config(
            data["list_id"],
            data["list_name"],
            base,
            data["start"],
            token,
            bindings,
            data.get("enabled") is True,
        )
    except (ValueError, TypeError, KeyError, AttributeError) as exc:
        raise SyncError("configuration") from exc


class GoogleTasks:
    def __init__(self, config):
        self.config = config
        info = private_json(config.token)
        if set(info.get("scopes") or []) != {SCOPE}:
            raise SyncError("authorization")
        try:
            creds = Credentials.from_authorized_user_info(info, scopes=[SCOPE])
            self.session = AuthorizedSession(creds, max_refresh_attempts=0)
        except (ValueError, KeyError, TypeError) as exc:
            raise SyncError("authorization") from exc
        self.path = "/lists/" + config.list_id + "/tasks"

    def request(self, method, path, **options):
        try:
            response = self.session.request(
                method, API + path, timeout=(5, 20), allow_redirects=False, **options
            )
        except RefreshError:
            raise SyncError("authorization") from None
        except (RequestException, TransportError):
            raise SyncError("unknown" if method == "POST" else "retry") from None
        code = response.status_code
        if code in (401, 403):
            raise SyncError("authorization")
        if code in (404, 410, 412):
            raise SyncError("changed")
        if code == 429:
            raise SyncError("retry")
        if not 200 <= code < 300:
            raise SyncError(
                "unknown" if method == "POST" and code >= 500 else "retry" if code >= 500 else "request"
            )
        try:
            value = response.json()
            if isinstance(value, dict):
                return value
        except ValueError:
            pass
        raise SyncError("unknown" if method == "POST" else "retry")

    def snapshot(self):
        target = self.request("GET", "/users/@me/lists/" + self.config.list_id)
        if target.get("id") != self.config.list_id or target.get("title") != self.config.list_name:
            raise SyncError("target")
        params = {"maxResults": 100, "showCompleted": "true", "showHidden": "true", "showDeleted": "true"}
        tasks = {}
        seen = set()
        while True:
            page = self.request("GET", self.path, params=params)
            for item in page.get("items", []):
                if not item.get("id") or item["id"] in tasks:
                    raise SyncError("retry")
                tasks[item["id"]] = item
            token = page.get("nextPageToken")
            if not token:
                return tasks
            if token in seen:
                raise SyncError("retry")
            seen.add(token)
            params["pageToken"] = token

    def get(self, task_id):
        return self.request("GET", self.path + "/" + quote(task_id, safe=""))

    def create(self, fields):
        return self.request("POST", self.path, json=fields)

    def update(self, task, fields):
        if not task.get("etag"):
            raise SyncError("changed")
        return self.request(
            "PATCH",
            self.path + "/" + quote(task["id"], safe=""),
            headers={"If-Match": task["etag"]},
            json=fields,
        )

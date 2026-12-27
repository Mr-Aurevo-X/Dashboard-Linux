# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

"""Read-only GitHub Latest check. Never downloads the Flatpak."""
from __future__ import annotations

import json
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from dashboard.paths import read_version
from dashboard.prefs import set_update_check, settings_path, update_check_enabled, language as current_language

# The repository moves from the first owner to the second; links under both are valid.
# The queried address keeps the first one: GitHub redirects it after the move.
OWNERS = ("Mr-Aurevo-X", "MrAurevo")
REPO = "Mr-Aurevo-X/Dashboard-Linux"
REPO_URL = "https://github.com/Mr-Aurevo-X/Dashboard-Linux"
ASSET_NAME = "Dashboard.flatpak"

_ALLOWED_API_HOSTS = frozenset({"api.github.com"})
_RELEASE_HOST = "github.com"
_OWNERS_LOWER = frozenset(owner.lower() for owner in OWNERS)
_REPO_NAME = "Dashboard-Linux"


def normalize_version(raw: str | None) -> str:
    text = (raw or "").strip()
    if not text:
        return ""
    if text.lower().startswith("v") and len(text) > 1 and text[1].isdigit():
        return text
    if text[0].isdigit():
        return f"v{text}"
    return text


def _version_tuple(raw: str | None) -> tuple[int, ...]:
    text = normalize_version(raw)
    if text.lower().startswith("v"):
        text = text[1:]
    parts: list[int] = []
    for piece in text.replace("-", ".").split("."):
        if not piece:
            continue
        digits = ""
        for char in piece:
            if char.isdigit():
                digits += char
            else:
                break
        if not digits:
            break
        parts.append(int(digits))
    return tuple(parts) if parts else (0,)


def is_remote_newer(remote: str | None, local: str | None) -> bool:
    return _version_tuple(remote) > _version_tuple(local)


def _assert_api_url(url: str) -> None:
    parsed = urllib.parse.urlparse(url)
    if parsed.scheme != "https":
        raise ValueError(f"non-HTTPS URL rejected: {url!r}")
    host = (parsed.hostname or "").lower()
    if host not in _ALLOWED_API_HOSTS:
        raise ValueError(f"host not allowlisted: {host!r}")


def _api_latest_release(repo: str) -> dict[str, Any]:
    if repo != REPO:
        raise ValueError(f"release repo not allowlisted: {repo!r}")
    url = f"https://api.github.com/repos/{repo}/releases/latest"
    _assert_api_url(url)
    req = urllib.request.Request(
        url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": "Dashboard-Linux-ReleaseNotice",
            "X-GitHub-Api-Version": "2022-11-28",
        },
    )
    with urllib.request.urlopen(req, timeout=8) as resp:  # noqa: S310
        payload = json.loads(resp.read().decode("utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("release payload is not an object")
    return payload


def pref_view() -> dict[str, Any]:
    return {
        "ok": True,
        "checkGithubUpdates": update_check_enabled(),
        "path": str(settings_path()),
        "repoUrl": REPO_URL,
        "language": current_language(),
    }


def set_pref(enabled: bool) -> dict[str, Any]:
    result = set_update_check(bool(enabled))
    result["repoUrl"] = REPO_URL
    result["language"] = current_language()
    return result


def check_latest() -> dict[str, Any]:
    """Compare VERSION to GitHub Latest. Never downloads the Flatpak."""
    local = normalize_version(read_version()) or read_version()
    if not update_check_enabled():
        return {
            "ok": True,
            "updateAvailable": False,
            "skipped": True,
            "reason": "checkGithubUpdates disabled",
            "local": local,
            "repo": REPO,
            "checkGithubUpdates": False,
            "message": None,
            "error": None,
        }
    try:
        raw = _api_latest_release(REPO)
    except urllib.error.HTTPError as exc:
        return {"ok": False, "updateAvailable": False, "error": f"HTTP {exc.code}", "local": local, "repo": REPO, "checkGithubUpdates": True}
    except Exception as exc:  # noqa: BLE001
        return {"ok": False, "updateAvailable": False, "error": str(exc), "local": local, "repo": REPO, "checkGithubUpdates": True}

    tag = str(raw.get("tag_name") or "").strip()
    page = validate_release_url(str(raw.get("html_url") or ""))
    html = page["url"] if page["ok"] else f"{REPO_URL}/releases/latest"
    names = [str(item.get("name") or "") for item in (raw.get("assets") or []) if isinstance(item, dict)]
    remote = normalize_version(tag) or tag
    if not remote:
        return {"ok": False, "updateAvailable": False, "error": "no release", "local": local, "repo": REPO, "checkGithubUpdates": True}
    return {
        "ok": True,
        "error": None,
        "updateAvailable": bool(remote) and is_remote_newer(remote, local),
        "local": local,
        "remote": remote,
        "repo": REPO,
        "asset": ASSET_NAME,
        "hasZip": ASSET_NAME in names,
        "releaseUrl": html,
        "checkGithubUpdates": True,
        "message": None,
    }


def validate_release_url(url: str) -> dict[str, Any]:
    raw = (url or "").strip() or f"{REPO_URL}/releases/latest"
    parsed = urllib.parse.urlparse(raw)
    parts = parsed.path.split("/")  # "", owner, repository, "releases", ...
    if (
        parsed.scheme != "https"
        or parsed.netloc.lower() != _RELEASE_HOST  # exact: no user info, no port
        or len(parts) < 4
        or parts[1].lower() not in _OWNERS_LOWER
        or parts[2] != _REPO_NAME
        or parts[3] != "releases"
        or ".." in urllib.parse.unquote(parsed.path)
        or "\\" in raw
    ):
        return {"ok": False, "error": "release URL rejected"}
    return {"ok": True, "url": raw}

# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

"""About data for Dashboard Linux: legal files, support links, local paths. No git checkout path."""
from __future__ import annotations

import json
import os
import re
import urllib.parse
from pathlib import Path
from typing import Any

from dashboard.paths import APP_ID, share_dir, user_dir
from dashboard.prefs import settings_path
from dashboard.release_notice import REPO_URL

SUPPORT_URLS = {"discord": "https://discord.com/users/406891052516114442"}
_ALLOWED_SUPPORT_HOSTS = frozenset({"discord.com"})
_LEGAL_DOCS = frozenset({"terms", "privacy", "mentions", "notices"})
_LEGAL_LANGS = frozenset({"fr", "en"})
_LEGAL_MAX_BYTES = 100_000
_ASSET_ID = re.compile(r"^[a-z0-9]{1,32}$")
_CLONE_MARKERS = ("dev central tree", "03_standalones", "dashboard-linux")


def _looks_like_clone(path: Path) -> bool:
    text = str(path).replace("\\", "/").lower()
    return any(marker in text for marker in _CLONE_MARKERS)


def local_paths() -> dict[str, Any]:
    rows: list[dict[str, str]] = []
    if os.environ.get("FLATPAK_ID"):
        rows.append({
            "id": "app",
            "path": f"flatpak uninstall {APP_ID}",
        })
    data = user_dir()
    if not _looks_like_clone(data):
        rows.append({"id": "data", "path": str(data)})
    rows.append({"id": "settings", "path": str(settings_path())})
    return {"ok": True, "paths": rows}


def legal_document(name: str, lang: str) -> dict[str, Any]:
    doc = str(name or "").strip().lower()
    language = str(lang or "").strip().lower()
    if doc not in _LEGAL_DOCS or language not in _LEGAL_LANGS:
        return {"ok": False, "error": "document refusé"}
    path = (share_dir() / "ui" / "legal" / f"{doc}.{language}.md").resolve()
    root = (share_dir() / "ui" / "legal").resolve()
    if root not in path.parents or not path.is_file():
        return {"ok": False, "error": "document introuvable"}
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as exc:
        return {"ok": False, "error": str(exc)}
    if len(text.encode("utf-8")) > _LEGAL_MAX_BYTES:
        return {"ok": False, "error": "document trop long"}
    return {"ok": True, "name": doc, "lang": language, "text": text}


def validate_support_url(kind: str) -> dict[str, Any]:
    url = SUPPORT_URLS.get(str(kind or "").strip().lower(), "")
    parsed = urllib.parse.urlparse(url)
    host = (parsed.hostname or "").lower()
    if parsed.scheme != "https" or host not in _ALLOWED_SUPPORT_HOSTS:
        return {"ok": False, "error": "lien refusé"}
    return {"ok": True, "url": url}


def _catalog() -> list[dict[str, Any]]:
    path = share_dir() / "data" / "crypto_donations.json"
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return []
    assets = raw.get("assets") if isinstance(raw, dict) else None
    if not isinstance(assets, list):
        return []
    out = []
    for item in assets:
        if not isinstance(item, dict):
            continue
        asset_id = str(item.get("id") or "")
        address = str(item.get("address") or "")
        if not _ASSET_ID.match(asset_id) or not address:
            continue
        out.append({
            "id": asset_id,
            "symbol": str(item.get("symbol") or ""),
            "name": str(item.get("name") or ""),
            "network": str(item.get("network") or ""),
            "address": address,
            "note": str(item.get("note") or ""),
        })
    return out


def list_donations() -> dict[str, Any]:
    return {"ok": True, "assets": _catalog()}


def donation_address(asset_id: str) -> dict[str, Any]:
    if not _ASSET_ID.match(str(asset_id or "")):
        return {"ok": False, "error": "actif refusé"}
    for item in _catalog():
        if item["id"] == asset_id:
            return {"ok": True, "id": asset_id, "address": item["address"], "symbol": item["symbol"], "network": item["network"]}
    return {"ok": False, "error": "actif inconnu"}


def repo_url() -> dict[str, Any]:
    return {"ok": True, "url": REPO_URL}


def about_path(path_id: str) -> dict[str, Any]:
    wanted = str(path_id or "")
    for row in local_paths()["paths"]:
        if row["id"] == wanted:
            return {"ok": True, "id": wanted, "path": row["path"]}
    return {"ok": False, "error": "chemin inconnu"}

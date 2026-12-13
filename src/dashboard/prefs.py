# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

"""Dashboard preferences on this machine: language, the optional GitHub check and the optional reverse DNS."""
from __future__ import annotations

import json
from typing import Any

from dashboard.paths import user_dir


def settings_path():
    return user_dir() / "settings.json"


def read_settings() -> dict[str, Any]:
    path = settings_path()
    if not path.is_file():
        return {}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}
    return data if isinstance(data, dict) else {}


def write_settings_merge(patch: dict[str, Any]) -> dict[str, Any]:
    current = read_settings()
    current.update(patch or {})
    path = settings_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(current, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return current


def update_check_enabled() -> bool:
    """Opt-in: no GitHub call until the user ticks the box (missing key = off, including older settings)."""
    return read_settings().get("checkGithubUpdates") is True


def set_update_check(enabled: bool) -> dict[str, Any]:
    write_settings_merge({"checkGithubUpdates": bool(enabled)})
    return {"ok": True, "checkGithubUpdates": bool(enabled), "path": str(settings_path())}


def reverse_dns_enabled() -> bool:
    """Opt-in: reverse DNS sends the remote IPs to the user's DNS server, so a missing key means off
    (including settings written before 0.8.2, when the option lived in the UI and defaulted to on)."""
    return read_settings().get("reverseDns") is True


def reverse_dns_view() -> dict[str, Any]:
    settings = read_settings()
    return {"ok": True, "reverseDns": settings.get("reverseDns") is True, "set": "reverseDns" in settings}


def set_reverse_dns(enabled: bool) -> dict[str, Any]:
    write_settings_merge({"reverseDns": bool(enabled)})
    return {"ok": True, "reverseDns": bool(enabled), "path": str(settings_path())}


def agent_args(method: str, args: list) -> list:
    """The shell owns the reverse DNS choice: conn_stats never resolves unless the user turned it on."""
    if method == "conn_stats":
        return [reverse_dns_enabled()]
    return args


def language() -> str:
    lang = str(read_settings().get("language") or "").strip().lower()
    return lang if lang in ("fr", "en") else "fr"


def set_language(lang: str) -> dict[str, Any]:
    value = str(lang or "").strip().lower()
    if value not in ("fr", "en"):
        return {"ok": False, "error": "language must be fr or en"}
    write_settings_merge({"language": value})
    return {"ok": True, "language": value, "path": str(settings_path())}

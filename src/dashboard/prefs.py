# Copyright (c) 2026 Mr-Aurevo-X. All rights reserved.
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

"""Dashboard preferences on this machine: language and the optional GitHub check."""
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


def language() -> str:
    lang = str(read_settings().get("language") or "").strip().lower()
    return lang if lang in ("fr", "en") else "fr"


def set_language(lang: str) -> dict[str, Any]:
    value = str(lang or "").strip().lower()
    if value not in ("fr", "en"):
        return {"ok": False, "error": "language must be fr or en"}
    write_settings_merge({"language": value})
    return {"ok": True, "language": value, "path": str(settings_path())}

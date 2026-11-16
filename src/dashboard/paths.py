# Copyright (c) 2026 Mr-Aurevo-X. All rights reserved.
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

"""Installed (/app/share/dashboard) and source-tree asset lookup, per-user state dir."""
from __future__ import annotations

import os
from pathlib import Path

APP_ID = "io.github.mraurevox.Dashboard"
_PKG_DIR = Path(__file__).resolve().parent
_SOURCE_ROOT = _PKG_DIR.parents[1]


def share_dir() -> Path:
    """Folder holding ui/, data/ and VERSION: the source checkout, else <prefix>/share/dashboard
    (the package itself lives in <prefix>/lib/dashboard)."""
    if (_SOURCE_ROOT / "ui" / "index.html").is_file():
        return _SOURCE_ROOT
    return _SOURCE_ROOT / "share" / "dashboard"


def ui_dir() -> Path:
    return share_dir() / "ui"


def geo_dir() -> Path:
    return share_dir() / "data" / "geo"


def user_dir() -> Path:
    """DASHBOARD_USER_DIR is set by the Flatpak shell so the host-side agent writes into the app's data dir."""
    override = os.environ.get("DASHBOARD_USER_DIR")
    if override:
        return Path(override)
    base = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local" / "share")
    return Path(base) / "dashboard"


def read_version() -> str:
    try:
        return (share_dir() / "VERSION").read_text(encoding="utf-8").strip() or "0.0.0"
    except OSError:
        return "0.0.0"

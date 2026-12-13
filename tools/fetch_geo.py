#!/usr/bin/env python3
# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

"""Developer helper for a source checkout: fetch the DB-IP Lite databases pinned in the Flatpak manifest
(same URL, same sha256) and unpack them into data/geo. The Flatpak build does this itself through
flatpak-builder; the app never downloads anything at run time.

Usage: python3 tools/fetch_geo.py
"""
from __future__ import annotations

import gzip
import hashlib
import re
import sys
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "io.github.mraurevox.Dashboard.yml"
DEST = ROOT / "data" / "geo"
_URL_RE = re.compile(r"^https://download\.db-ip\.com/free/(dbip-(?:country|asn)-lite)-\d{4}-\d{2}\.mmdb\.gz$")
_TYPES = {"dbip-country-lite": b"DBIP-Country-Lite", "dbip-asn-lite": b"DBIP-ASN-Lite"}


class GeoFetchError(Exception):
    pass


def pinned_sources(manifest_text: str) -> list[tuple[str, str]]:
    """(url, sha256) of every DB-IP file source of the manifest, in order."""
    found: list[tuple[str, str]] = []
    url = ""
    for line in manifest_text.splitlines():
        stripped = line.strip()
        if stripped.startswith("url:"):
            url = stripped[4:].strip()
        elif stripped.startswith("sha256:") and url:
            if _URL_RE.match(url):
                found.append((url, stripped[7:].strip()))
            url = ""
    return found


def unpack(data: bytes, sha256: str, expected_type: bytes) -> bytes:
    if hashlib.sha256(data).hexdigest() != sha256:
        raise GeoFetchError("sha256 mismatch")
    try:
        raw = gzip.decompress(data)
    except (OSError, EOFError) as exc:
        raise GeoFetchError(f"not gzip: {exc}") from exc
    if b"\xab\xcd\xefMaxMind.com" not in raw[-200_000:] or expected_type not in raw[-200_000:]:
        raise GeoFetchError(f"not a {expected_type.decode()} database")
    return raw


def main() -> int:
    sources = pinned_sources(MANIFEST.read_text(encoding="utf-8"))
    if len(sources) != len(_TYPES):
        print("manifest: DB-IP sources not found", file=sys.stderr)
        return 1
    DEST.mkdir(parents=True, exist_ok=True)
    for url, sha in sources:
        name = _URL_RE.match(url).group(1)  # type: ignore[union-attr]
        req = urllib.request.Request(url, headers={"User-Agent": "dashboard-fetch-geo"})  # noqa: S310
        with urllib.request.urlopen(req, timeout=60) as resp:  # noqa: S310 — fixed https URL from the manifest
            raw = unpack(resp.read(), sha, _TYPES[name])
        out = DEST / f"{name}.mmdb"
        tmp = out.with_suffix(".tmp")
        tmp.write_bytes(raw)
        tmp.replace(out)
        print(f"{out} ({len(raw)} bytes)")
    return 0


if __name__ == "__main__":
    sys.exit(main())

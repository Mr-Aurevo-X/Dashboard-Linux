#!/usr/bin/env python3
# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

"""Developer helper for a source checkout: fetch the DB-IP Lite databases pinned in the Flatpak manifest
(same URL, same sha256) and unpack them into data/geo. The Flatpak build does this itself through
flatpak-builder; the app never downloads anything at run time.

DB-IP publishes one edition a month and removes the old ones, so a pinned month stops downloading after a while.
--update pins another month: it downloads both files, checks that they are the expected databases, then rewrites
the month and the sha256 in the manifest and the month in THIRD_PARTY_NOTICES.md. Nothing is written if a step
fails. Review the diff, then build. The databases themselves are never committed (data/geo is ignored by git).

Usage:
  python3 tools/fetch_geo.py                     fetch the pinned databases into data/geo
  python3 tools/fetch_geo.py --update            pin the current month (UTC)
  python3 tools/fetch_geo.py --update 2027-01    pin that month
"""
from __future__ import annotations

import argparse
import gzip
import hashlib
import http.client
import re
import sys
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "io.github.mraurevox.Dashboard.yml"
NOTICES = ROOT / "THIRD_PARTY_NOTICES.md"
DEST = ROOT / "data" / "geo"
_URL = "https://download.db-ip.com/free/{name}-{month}.mmdb.gz"
_URL_RE = re.compile(r"^https://download\.db-ip\.com/free/(dbip-(?:country|asn)-lite)-(\d{4}-\d{2})\.mmdb\.gz$")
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


def download(url: str) -> bytes:
    req = urllib.request.Request(url, headers={"User-Agent": "dashboard-fetch-geo"})  # noqa: S310
    try:
        with urllib.request.urlopen(req, timeout=60) as resp:  # noqa: S310 — fixed https host, see _URL_RE
            return resp.read()
    except urllib.error.HTTPError as exc:
        if exc.code == 404:
            raise GeoFetchError(
                f"{url} does not exist (HTTP 404). DB-IP removes old months and publishes each month at its start. "
                "Pin an available one: python3 tools/fetch_geo.py --update [YYYY-MM]"
            ) from exc
        raise GeoFetchError(f"{url}: HTTP {exc.code}") from exc
    except (OSError, http.client.HTTPException) as exc:
        raise GeoFetchError(f"{url}: {exc}") from exc


def _replace(text: str, old: str, new: str, count: int, where: str) -> str:
    if text.count(old) != count:
        raise GeoFetchError(f"{where}: expected {old!r} {count} time(s), found {text.count(old)}; nothing written")
    return text.replace(old, new)


def repin(manifest: str, notices: str, month: str, hashes: dict[str, str]) -> tuple[str, str]:
    """The manifest and the notices with every DB-IP source moved to `month` and its new sha256."""
    old_months = set()
    for url, old_sha in pinned_sources(manifest):
        name, old_month = _URL_RE.match(url).groups()  # type: ignore[union-attr]
        old_months.add(old_month)
        # Twice: the gunzip command and the source URL.
        manifest = _replace(manifest, f"{name}-{old_month}.mmdb.gz", f"{name}-{month}.mmdb.gz", 2, MANIFEST.name)
        manifest = _replace(manifest, old_sha, hashes[name], 1, MANIFEST.name)
    if len(old_months) != 1:
        raise GeoFetchError(f"{MANIFEST.name}: the DB-IP sources are not pinned to one single month")
    notices = _replace(notices, f"monthly edition {old_months.pop()}", f"monthly edition {month}", 1, NOTICES.name)
    return manifest, notices


def update(month: str) -> None:
    hashes = {}
    for name, expected_type in _TYPES.items():
        data = download(_URL.format(name=name, month=month))
        hashes[name] = hashlib.sha256(data).hexdigest()
        unpack(data, hashes[name], expected_type)
        print(f"{name} {month} sha256 {hashes[name]}")
    manifest, notices = repin(
        MANIFEST.read_text(encoding="utf-8"), NOTICES.read_text(encoding="utf-8"), month, hashes
    )
    MANIFEST.write_text(manifest, encoding="utf-8")
    NOTICES.write_text(notices, encoding="utf-8")
    print(f"{MANIFEST.name} and {NOTICES.name} pinned to {month}: review the diff, then build.")


def fetch_pinned() -> None:
    sources = pinned_sources(MANIFEST.read_text(encoding="utf-8"))
    if len(sources) != len(_TYPES):
        raise GeoFetchError("manifest: DB-IP sources not found")
    DEST.mkdir(parents=True, exist_ok=True)
    for url, sha in sources:
        name = _URL_RE.match(url).group(1)  # type: ignore[union-attr]
        raw = unpack(download(url), sha, _TYPES[name])
        out = DEST / f"{name}.mmdb"
        tmp = out.with_suffix(".tmp")
        tmp.write_bytes(raw)
        tmp.replace(out)
        print(f"{out} ({len(raw)} bytes)")


def _month(text: str) -> str:
    if not re.fullmatch(r"20[0-9]{2}-(0[1-9]|1[0-2])", text):
        raise argparse.ArgumentTypeError(f"{text!r} is not a month (YYYY-MM)")
    return text


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="DB-IP Lite databases pinned in the Flatpak manifest.")
    parser.add_argument("--update", nargs="?", type=_month, metavar="YYYY-MM",
                        const=datetime.now(timezone.utc).strftime("%Y-%m"),
                        help="pin this month (default: the current one) instead of fetching the pinned one")
    args = parser.parse_args(argv)
    try:
        if args.update:
            update(args.update)
        else:
            fetch_pinned()
    except GeoFetchError as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

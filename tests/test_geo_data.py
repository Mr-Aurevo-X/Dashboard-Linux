# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

"""DB-IP Lite: pinned at build time in the manifest, no GeoLite2 left, known public IPs resolve to their country."""
from __future__ import annotations

import ast
import gzip
import hashlib
import os
import socket
import sys
import unittest
from pathlib import Path

from dashboard import mmdb
from dashboard.paths import geo_dir

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))

import fetch_geo  # noqa: E402

_GEO = Path(os.environ.get("DASHBOARD_GEO_DIR") or geo_dir())
_HAVE_DB = (_GEO / mmdb.COUNTRY_DB).is_file() and (_GEO / mmdb.ASN_DB).is_file()


@unittest.skipUnless(_HAVE_DB, f"DB-IP databases missing in {_GEO}: run python3 tools/fetch_geo.py")
class BundledGeoTests(unittest.TestCase):
    def setUp(self) -> None:
        self.geo = mmdb.Geo(_GEO)

    def test_known_public_ips_resolve_to_their_country(self) -> None:
        self.assertTrue(self.geo.available)
        code, name, org = self.geo.lookup(socket.inet_aton("8.8.8.8"))
        self.assertEqual(code, "US")
        self.assertEqual(name, "États-Unis")
        self.assertIn("(AS15169)", org)
        self.assertEqual(self.geo.lookup(socket.inet_aton("1.1.1.1"))[0], "AU")
        self.assertEqual(self.geo.lookup(socket.inet_aton("193.190.0.1"))[0], "BE")  # Belnet
        code6, _, org6 = self.geo.lookup(socket.inet_pton(socket.AF_INET6, "2001:4860:4860::8888"))
        self.assertEqual(len(code6), 2)
        self.assertIn("(AS15169)", org6)

    def test_private_address_has_no_country(self) -> None:
        self.assertEqual(self.geo.lookup(socket.inet_aton("192.168.1.1"))[0], "")


class ManifestPinTests(unittest.TestCase):
    def test_dbip_sources_are_pinned_by_url_and_sha256(self) -> None:
        sources = fetch_geo.pinned_sources((ROOT / "io.github.mraurevox.Dashboard.yml").read_text(encoding="utf-8"))
        self.assertEqual(len(sources), 2)
        for url, sha in sources:
            self.assertTrue(url.startswith("https://download.db-ip.com/free/dbip-"), url)
            self.assertRegex(sha, r"^[0-9a-f]{64}$")
        names = sorted(fetch_geo._URL_RE.match(u).group(1) for u, _ in sources)  # noqa: SLF001
        self.assertEqual(names, ["dbip-asn-lite", "dbip-country-lite"])

    def test_no_geolite_left(self) -> None:
        self.assertFalse(list((ROOT / "data" / "geo").glob("GeoLite2-*")))
        for path in [*ROOT.glob("*.md"), *ROOT.glob("ui/**/*"), *ROOT.glob("src/**/*.py"), ROOT / "NOTICE",
                     ROOT / "io.github.mraurevox.Dashboard.yml", ROOT / "data" / "io.github.mraurevox.Dashboard.metainfo.xml"]:
            if path.is_file() and path.suffix not in (".woff2",) and path.name not in ("AUDIT.md", "CHANGELOG.md"):
                text = path.read_text(encoding="utf-8", errors="ignore")
                self.assertNotIn("GeoLite", text, path)
                self.assertNotIn("www.maxmind.com", text.lower(), path)  # the .mmdb format marker stays "MaxMind.com"

    def test_unpack_checks_hash_and_type(self) -> None:
        fake = gzip.compress(b"x" * 64 + b"\xab\xcd\xefMaxMind.com" + b"DBIP-ASN-Lite")
        sha = hashlib.sha256(fake).hexdigest()
        self.assertTrue(fetch_geo.unpack(fake, sha, b"DBIP-ASN-Lite"))
        with self.assertRaises(fetch_geo.GeoFetchError):
            fetch_geo.unpack(fake, "0" * 64, b"DBIP-ASN-Lite")
        with self.assertRaises(fetch_geo.GeoFetchError):
            fetch_geo.unpack(fake, sha, b"DBIP-Country-Lite")

    def test_geo_code_has_no_network_import(self) -> None:
        for mod in ("mmdb.py", "connmon.py"):
            tree = ast.parse((ROOT / "src" / "dashboard" / mod).read_text(encoding="utf-8"))
            imported = {a.name.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
            imported |= {(n.module or "").split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
            self.assertFalse(imported & {"urllib", "http", "requests", "ssl"}, mod)


if __name__ == "__main__":
    unittest.main()

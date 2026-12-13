# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

import os
import tempfile
import unittest
from pathlib import Path

from dashboard import about_info, prefs, release_notice
from dashboard.paths import read_version


class ReleaseTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        os.environ["DASHBOARD_USER_DIR"] = self._tmp.name

    def tearDown(self) -> None:
        self._tmp.cleanup()
        os.environ.pop("DASHBOARD_USER_DIR", None)

    def test_version_order(self) -> None:
        self.assertTrue(release_notice.is_remote_newer("v0.8.0", "0.7.0"))
        self.assertFalse(release_notice.is_remote_newer("v0.7.0", "0.8.0"))

    def test_shipped_version(self) -> None:
        self.assertEqual(read_version(), "0.8.2")

    def test_version_is_consistent(self) -> None:
        import re

        import dashboard

        root = Path(__file__).resolve().parents[1]
        version = read_version()
        self.assertEqual(dashboard.__version__, version)
        meta = (root / "data" / "io.github.mraurevox.Dashboard.metainfo.xml").read_text(encoding="utf-8")
        self.assertEqual(re.search(r'<release version="([^"]+)"', meta).group(1), version)
        changelog = (root / "CHANGELOG.md").read_text(encoding="utf-8")
        self.assertEqual(re.search(r"^## (\S+)", changelog, re.M).group(1), version)

    def test_update_check_is_opt_in(self) -> None:
        self.assertFalse(prefs.update_check_enabled(), "first launch: no GitHub call")
        prefs.write_settings_merge({"language": "fr"})
        self.assertFalse(prefs.update_check_enabled(), "older settings.json without the key stay off")
        self.assertTrue(release_notice.check_latest()["skipped"])
        self.assertIs(release_notice.pref_view()["checkGithubUpdates"], False)
        prefs.set_update_check(True)
        self.assertTrue(prefs.update_check_enabled())

    def test_settings_roundtrip(self) -> None:
        self.assertFalse(prefs.update_check_enabled())
        prefs.set_language("en")
        prefs.set_update_check(False)
        self.assertEqual(prefs.language(), "en")
        self.assertFalse(prefs.update_check_enabled())
        again = prefs.read_settings()
        self.assertEqual(again["language"], "en")
        self.assertIs(again["checkGithubUpdates"], False)

    def test_release_url_allowlist(self) -> None:
        ok = release_notice.validate_release_url(
            "https://github.com/Mr-Aurevo-X/Dashboard-Linux/releases/tag/v0.8.0"
        )
        self.assertTrue(ok["ok"])
        blocked = release_notice.validate_release_url("https://github.com/Mr-Aurevo-X/Dashboard-Releases/releases")
        self.assertFalse(blocked["ok"])
        self.assertFalse(release_notice.validate_release_url("http://github.com/Mr-Aurevo-X/Dashboard-Linux/releases")["ok"])

    def test_disabled_check_does_not_need_network(self) -> None:
        prefs.set_update_check(False)
        result = release_notice.check_latest()
        self.assertTrue(result["skipped"])
        self.assertFalse(result["updateAvailable"])

    def test_legal_stays_in_tree_and_names_linux(self) -> None:
        doc = about_info.legal_document("privacy", "fr")
        self.assertTrue(doc["ok"])
        self.assertIn("Dashboard-Linux", doc["text"])
        self.assertNotIn("Npcap", doc["text"])
        missing = about_info.legal_document("../privacy", "fr")
        self.assertFalse(missing["ok"])

    def test_unknown_crypto_asset_rejected(self) -> None:
        self.assertFalse(about_info.donation_address("../btc")["ok"])
        self.assertFalse(about_info.donation_address("nope")["ok"])
        self.assertTrue(any(item["id"] == "btc" for item in about_info.list_donations()["assets"]))

    def test_source_checkout_is_not_an_install_path(self) -> None:
        ids = [row["id"] for row in about_info.local_paths()["paths"]]
        self.assertNotIn("app", ids)
        self.assertIn("settings", ids)
        for row in about_info.local_paths()["paths"]:
            self.assertNotIn("dev central tree", row["path"].lower())

# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

"""Updates work before and after the repository moves from Mr-Aurevo-X to MrAurevo (no network)."""
from __future__ import annotations

import email
import io
import json
import unittest
import urllib.request
import urllib.response
from unittest import mock

from dashboard import release_notice

PAGE = "https://github.com/MrAurevo/Dashboard-Linux/releases/tag/v99.0.0"
ASKED = "https://api.github.com/repos/Mr-Aurevo-X/Dashboard-Linux/releases/latest"
MOVED = "https://api.github.com/repositories/123456/releases/latest"


class MovedRepository(urllib.request.HTTPSHandler):
    """api.github.com after a transfer: 301 to /repositories/<id>, then the release."""

    def __init__(self, page: str = PAGE) -> None:
        super().__init__()
        self.page = page
        self.asked: list[str] = []

    def https_open(self, req):
        self.asked.append(req.full_url)
        if req.full_url == MOVED:
            code, headers = 200, ""
            body = {"tag_name": "v99.0.0", "html_url": self.page, "assets": []}
        else:
            code, headers, body = 301, f"Location: {MOVED}\n\n", {"message": "Moved Permanently"}
        answer = urllib.response.addinfourl(
            io.BytesIO(json.dumps(body).encode()), email.message_from_string(headers), req.full_url, code
        )
        answer.msg = "stub"
        return answer


class ReleaseOwnerTests(unittest.TestCase):
    def check(self, github: MovedRepository) -> dict:
        opener = urllib.request.build_opener(github)
        with mock.patch.object(urllib.request, "urlopen", opener.open), \
                mock.patch.object(release_notice, "update_check_enabled", return_value=True):
            return release_notice.check_latest()

    def test_both_owners_are_accepted(self) -> None:
        for good in (
            "https://github.com/Mr-Aurevo-X/Dashboard-Linux/releases/tag/v99.0.0",
            "https://github.com/mr-aurevo-x/Dashboard-Linux/releases/latest",
            PAGE,
            "https://github.com/mraurevo/Dashboard-Linux/releases/latest",
            "https://github.com/MrAurevo/Dashboard-Linux/releases",
        ):
            self.assertEqual(release_notice.validate_release_url(good), {"ok": True, "url": good})

    def test_everything_else_is_refused(self) -> None:
        for bad in (
            "https://github.com/mr-aurevo/Dashboard-Linux/releases/tag/v99.0.0",
            "https://github.com/mraurevox/Dashboard-Linux/releases/tag/v99.0.0",
            "https://github.com/evil/MrAurevo/Dashboard-Linux/releases/tag/v99.0.0",
            "https://github.com.evil.example/MrAurevo/Dashboard-Linux/releases/tag/v99.0.0",
            "https://github.com@evil.example/MrAurevo/Dashboard-Linux/releases/tag/v99.0.0",
            "https://evil.example@github.com/MrAurevo/Dashboard-Linux/releases/tag/v99.0.0",
            "https://github.com:8443/MrAurevo/Dashboard-Linux/releases/tag/v99.0.0",
            "http://github.com/MrAurevo/Dashboard-Linux/releases/tag/v99.0.0",
            "https://github.com/MrAurevo/Dashboard/releases/tag/v99.0.0",
            "https://github.com/MrAurevo/Dashboard-Linux-evil/releases/tag/v99.0.0",
            "https://github.com/MrAurevo/Dashboard-Linux",
            "https://github.com/MrAurevo/Dashboard-Linux/issues/releases",
            "https://github.com/MrAurevo/Dashboard-Linux/releases/../../../evil/x",
            "https://github.com/MrAurevo/Dashboard-Linux/releases/%2e%2e/%2E%2e/%2e%2e/evil/x",
            "https://github.com/MrAurevo/Dashboard-Linux/releases\\..\\..\\..\\evil",
        ):
            self.assertFalse(release_notice.validate_release_url(bad)["ok"], bad)

    def test_update_after_the_move_is_announced_and_opens(self) -> None:
        github = MovedRepository()
        result = self.check(github)
        self.assertEqual(github.asked, [ASKED, MOVED])
        self.assertTrue(result["updateAvailable"])
        self.assertEqual(result["releaseUrl"], PAGE)
        self.assertTrue(release_notice.validate_release_url(result["releaseUrl"])["ok"])

    def test_foreign_page_falls_back_to_the_releases_page(self) -> None:
        result = self.check(MovedRepository("https://evil.example/x"))
        self.assertTrue(result["updateAvailable"])
        self.assertEqual(result["releaseUrl"], "https://github.com/Mr-Aurevo-X/Dashboard-Linux/releases/latest")


if __name__ == "__main__":
    unittest.main()

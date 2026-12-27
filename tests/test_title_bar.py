# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later

"""The title bar shows the app name and its live version, nothing else."""
from __future__ import annotations

import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


class TitleBarTests(unittest.TestCase):
    def test_name_and_version_only(self) -> None:
        html = (ROOT / "ui" / "index.html").read_text(encoding="utf-8")
        bar = html[html.index('id="hubTitlebar"'):html.index("</header>")]
        self.assertIn('<strong class="hub-tool-name">Dashboard</strong>', bar)
        self.assertIn('class="hub-tool-version" id="hubVersion"></span>', bar)
        self.assertNotRegex(bar, r"Mr-Aurevo-X|\bMX\b")
        self.assertIn("<title>Dashboard</title>", html)

    def test_version_is_read_not_hardcoded(self) -> None:
        self.assertIn('$("hubVersion").textContent = r.version', (ROOT / "ui" / "app.js").read_text(encoding="utf-8"))
        shell = (ROOT / "src" / "dashboard" / "shell.py").read_text(encoding="utf-8")
        self.assertTrue(re.search(r'title=f"Dashboard \{read_version\(\)\}"', shell))


if __name__ == "__main__":
    unittest.main()

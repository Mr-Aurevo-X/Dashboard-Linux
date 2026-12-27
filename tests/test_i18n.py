# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later

"""French and English carry exactly the same keys, and the page uses no unknown key."""
from __future__ import annotations

import re
import unittest
from pathlib import Path

UI = Path(__file__).resolve().parents[1] / "ui"
_KEY = re.compile(r"^\s+([A-Za-z_][A-Za-z0-9_]*)\s*:", re.M)


def _block(src: str, start: int) -> str:
    """Text between the brace at `start` and its matching brace (strings skipped)."""
    depth = 0
    quote = ""
    i = start
    while i < len(src):
        c = src[i]
        if quote:
            if c == "\\":
                i += 2
                continue
            if c == quote:
                quote = ""
        elif c in "\"'`":
            quote = c
        elif c == "{":
            depth += 1
        elif c == "}":
            depth -= 1
            if depth == 0:
                return src[start + 1 : i]
        i += 1
    raise AssertionError("unbalanced braces")


def _lang_keys(src: str, table: str) -> dict[str, set[str]]:
    at = src.index(f"const {table} = {{")
    body = _block(src, src.index("{", at))
    out: dict[str, set[str]] = {}
    for lang in ("fr", "en"):
        m = re.search(rf"^\s+{lang}:\s*\{{", body, re.M)
        assert m, f"{table}.{lang} missing"
        inner = _block(body, m.end() - 1)
        out[lang] = set(_KEY.findall(inner))
    return out


class I18nTests(unittest.TestCase):
    def test_dictionaries_have_the_same_keys(self) -> None:
        for path, table in (("i18n.js", "DICT"), ("support-crypto.js", "I18N"), ("support-crypto.js", "NOTE_LABELS")):
            keys = _lang_keys((UI / path).read_text(encoding="utf-8"), table)
            with self.subTest(file=path, table=table):
                self.assertTrue(keys["fr"])
                self.assertEqual(sorted(keys["fr"] - keys["en"]), [], "only in fr")
                self.assertEqual(sorted(keys["en"] - keys["fr"]), [], "only in en")

    def test_page_uses_only_known_keys(self) -> None:
        keys = _lang_keys((UI / "i18n.js").read_text(encoding="utf-8"), "DICT")["fr"]
        html = (UI / "index.html").read_text(encoding="utf-8")
        used = set(re.findall(r'data-i18n(?:-placeholder|-title|-aria)?="([^"]+)"', html))
        self.assertTrue(used)
        self.assertEqual(sorted(used - keys), [])


class UnitTests(unittest.TestCase):
    def test_no_french_unit_left_in_the_scripts(self) -> None:
        for path in UI.glob("*.js"):
            if path.name != "i18n.js":
                self.assertNotRegex(path.read_text(encoding="utf-8"), r"tr/min|[^/]\bMo/s", path.name)

    def test_language_change_translates_the_page_only_once(self) -> None:
        """A second applyDom() after the tabs redraw would put « Processor » back over the processor name."""
        src = (UI / "app.js").read_text(encoding="utf-8")
        at = src.index('document.addEventListener("dash:lang"')
        listener = _block(src, src.index("{", at))
        self.assertNotIn("applyDom", listener)
        for name in re.findall(r"\b(\w+)\(", listener):
            found = re.search(rf"function {name}\([^)]*\) \{{", src)
            if found:
                self.assertNotIn("applyDom", _block(src, found.end() - 1), name)


if __name__ == "__main__":
    unittest.main()

# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later

"""The Python engine answers in French: every text of it that reaches the screen has an English translation.

The guard reads the engine's source, so a new French message fails here until it is translated in
ENGINE_EN / ENGINE_EN_RULES (ui/i18n.js), or listed in NOT_SHOWN with the reason."""
from __future__ import annotations

import ast
import json
import re
import unittest
from pathlib import Path

from dashboard import gpu, hwsensors, net, netlink, sysinfo

try:
    import gi

    gi.require_version("JavaScriptCore", "6.0")
    from gi.repository import JavaScriptCore
except (ImportError, ValueError):
    JavaScriptCore = None

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src" / "dashboard"
UI = ROOT / "ui"

SAME_IN_ENGLISH = {"3D", "Sync boost"}
# The page replaces these modules' errors with its own text, or ignores them.
SILENT_MODULES = {
    "about_info.py",  # app.js / support-crypto.js: docFail, fail, or a hidden hint
    "release_notice.py",  # app.js checkRelease: any error means no banner
    "mmdb.py",  # Geo turns a bad database into "unavailable"
    "prefs.py",  # the page only sends fr / en
}
NOT_SHOWN = {
    "/proc/stat illisible": "cpu.js skips a sample that is not ok",
    "/proc/meminfo illisible": "memory.js skips a sample that is not ok",
    "volume non monté": "storage.js ignores the answer of open_drive",
    "xdg-open introuvable": "storage.js ignores the answer of open_drive",
    "aucun clic en cours": "hub-chrome.js ignores it",
    "redimensionnement impossible (X)": "hub-chrome.js ignores it",
    "position de fenêtre indisponible": "hub-chrome.js falls back to window_start_resize",
    "hôte": "AgentLink.mode, never sent to the page",
    "Établi": "parse_proc_net is not used by the app: the states shown come from netlink.TCP_STATES",
    "SYN envoyé": "same", "SYN reçu": "same", "Fermé": "same", "Écoute": "same",
    "agrégat": "only inside « Virtuel (…) », checked as a whole", "pont": "same", "Virtuel (X)": "same",
    "(fermée)": "connections.js shows its own closedProg text",
}
_HINT_START = "Aucun contrôleur de ventilateurs carte mère"  # sensors.hint: no page script reads it
_FRENCH = re.compile(
    r"[àâçéèêëîïôùûœÀÂÇÉÈÊÔ«»]|\b(?:aucune?|carte|processeur|virtuel|virtualisation|thermique|copie|calcul|de|du|des|la|le|les|une?"
    r"|pont|non|pas|impossible|introuvable|illisible|inconnue?|indisponible|trop|rapport|fichiers?|tous)\b", re.I)


def _template(node: ast.AST) -> str | None:
    """Text of a constant or an f-string, its variables replaced by X."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        return node.value
    if isinstance(node, ast.JoinedStr):
        return "".join(str(p.value) if isinstance(p, ast.Constant) else "X" for p in node.values)
    return None


def _source_texts() -> dict[str, str]:
    """text → file:line, for the error values and raised messages (any language) and every French-looking text."""
    out: dict[str, str] = {}
    for path in sorted(SRC.glob("*.py")):
        if path.name in SILENT_MODULES:
            continue
        tree = ast.parse(path.read_text(encoding="utf-8"))
        skip = {id(n.value) for n in ast.walk(tree) if isinstance(n, ast.Expr)}
        skip |= {id(p) for n in ast.walk(tree) if isinstance(n, ast.JoinedStr) for p in n.values}
        # The file dialogs are drawn by GTK: they have their own FR / EN table.
        skip |= {
            id(n) for a in ast.walk(tree)
            if isinstance(a, ast.Assign) and any(getattr(t, "id", "") == "_DIALOG_TEXT" for t in a.targets)
            for n in ast.walk(a)
        }
        errors: set[int] = set()
        for n in ast.walk(tree):
            if isinstance(n, ast.Dict):
                for key, value in zip(n.keys, n.values):
                    if isinstance(key, ast.Constant) and key.value == "error":
                        errors |= {id(v) for v in ast.walk(value)}
            elif isinstance(n, ast.Raise) and isinstance(n.exc, ast.Call):
                errors |= {id(a) for a in n.exc.args}
        for n in ast.walk(tree):
            text = None if id(n) in skip else _template(n)
            if not text:
                continue
            if "\n" in text:  # the bridge script holds one message of its own
                found = re.findall(r'error: "([^"]+)"', text)
            else:
                found = [text] if _FRENCH.search(text) or (id(n) in errors and re.search(r"[a-z]{2}", text)) else []
            for item in found:
                out.setdefault(item, f"{path.name}:{n.lineno}")
    return out


def _table_texts() -> set[str]:
    out = {label for _bit, _key, label in gpu._THROTTLE} | set(gpu._ENGINE_LABELS.values())
    out |= {f"Virtuel ({label})" for _attr, label in net._VIRTUAL_KINDS}
    card, zone = hwsensors._pretty("r8169"), hwsensors._pretty("acpitz")
    out |= {f"{name}{suffix}" for name in (card, zone) for suffix in ("", " #2", " #2 (temp2)")}
    out |= {sysinfo._fmt_kib(32 * 1024), sysinfo._fmt_kib(32 << 20), f"8 × {sysinfo._fmt_kib(1 << 20)}"}
    return out


def _needed() -> dict[str, str]:
    texts = {t: at for t, at in _source_texts().items() if t not in NOT_SHOWN and not t.startswith(_HINT_START)}
    return {**dict.fromkeys(_table_texts(), "table"), **texts}


@unittest.skipIf(JavaScriptCore is None, "JavaScriptCore 6.0 not available")
class EngineTextTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.js = JavaScriptCore.Context.new()
        cls._eval(
            "var window = this; function CustomEvent() {}"
            "var document = { documentElement: {}, querySelectorAll: () => [], dispatchEvent() {}, getElementById: () => null };"
        )
        for name in ("i18n.js", "dash-core.js"):
            cls._eval((UI / name).read_text(encoding="utf-8"))

    @classmethod
    def _eval(cls, code: str) -> str:
        value = cls.js.evaluate(code, -1)
        exc = cls.js.get_exception()
        if exc is not None:
            raise AssertionError(exc.get_message())
        return value.to_string()

    def shown(self, text: str, lang: str) -> str:
        return self._eval(f"DashI18n.setLang({json.dumps(lang)}); Dash.engineText({json.dumps(text)})")

    def test_every_engine_text_has_an_english_version(self) -> None:
        needed = _needed()
        self.assertGreater(len(needed), 35)
        missing = []
        for text, where in needed.items():
            english = self.shown(text, "en")
            if text not in SAME_IN_ENGLISH and (english == text or _FRENCH.search(english)):
                missing.append(f"{where}: {text!r} -> {english!r}")
        self.assertEqual(missing, [])

    def test_french_mode_is_word_for_word(self) -> None:
        for text in _needed():
            self.assertEqual(self.shown(text, "fr"), text)

    def test_variables_are_kept(self) -> None:
        for text, english in (
            ("Carte réseau #2 (temp2)", "Network card #2 (temp2)"),
            ("8 × 32 Ko", "8 × 32 KB"),
            ("96 Mo", "96 MB"),
            ("a$&b est protégé (processus système ou Dashboard).", "a$&b is protected (system process or Dashboard)."),
            ("méthode inconnue : x", "unknown method: x"),
        ):
            self.assertEqual(self.shown(text, "en"), english)

    def test_unknown_text_is_unchanged(self) -> None:
        for text in ("Intel Ethernet I225-V", "[Errno 5] Input/output error", "constructor", "Calculatrice", ""):
            self.assertEqual(self.shown(text, "en"), text)
        self.assertEqual(self._eval("String(Dash.engineText(undefined))"), "undefined")

    def test_no_stale_exemption(self) -> None:
        self.assertEqual(sorted(set(NOT_SHOWN) - set(_source_texts())), [])


class DisplayTests(unittest.TestCase):
    def test_tcp_states_shown_are_kernel_names(self) -> None:
        for state in netlink.TCP_STATES.values():
            self.assertRegex(state, r"^[A-Z_0-9]+$")

    def test_scripts_translate_where_they_show(self) -> None:
        for name, calls in {
            "gpu.js": ("engineText(e.label)", "engineText(r.label)"),
            "network.js": ("engineText(a.description)",),
            "fans.js": ("engineText(f.name)", "engineText(f.hw)", "engineText(t.name)", "engineText(s.error)"),
            "cpu.js": ("engineText(c.name)", "engineText(k.label)", "engineText(f.name)", "engineText(res?.error)"),
            "memory.js": ("engineText(m.form)",),
            "connections.js": ("engineText(c.asn)", "engineText(res?.error)", "engineText(res.error)"),
            "diagnostic.js": ("engineText(res && res.error)",),
        }.items():
            src = (UI / name).read_text(encoding="utf-8")
            for call in calls:
                self.assertIn(call, src, name)

    def test_file_dialogs_have_both_languages(self) -> None:
        tree = ast.parse((SRC / "shell.py").read_text(encoding="utf-8"))
        table = next(
            ast.literal_eval(n.value) for n in tree.body
            if isinstance(n, ast.Assign) and getattr(n.targets[0], "id", "") == "_DIALOG_TEXT"
        )
        self.assertEqual(sorted(table), ["en", "fr"])
        self.assertEqual(sorted(table["fr"]), sorted(table["en"]))
        for text in table["en"].values():
            self.assertNotRegex(text, _FRENCH)


if __name__ == "__main__":
    unittest.main()

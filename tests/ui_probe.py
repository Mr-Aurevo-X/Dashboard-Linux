# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

"""Dev check: opens the real window, visits every tab and prints its visible text (and JS errors).

Inside the installed Flatpak (host agent mode):
  flatpak run --filesystem="$PWD" --command=python3 --env=PYTHONPATH=/app/lib io.github.mraurevox.Dashboard tests/ui_probe.py
"""
from __future__ import annotations

import sys

from gi.repository import GLib

from dashboard.shell import DashboardApp

TABS = ("cpu", "gpu", "memory", "fans", "storage", "battery", "network", "connections")
SETTLE_MS = 3500
# About dialog, legal documents and FR/EN switch; the saved language is restored afterwards.
_EXTRA_JS = """
(async () => {
  const api = window.pywebview.api;
  const out = {};
  out.version = (await api.get_version()).version;
  const lang = (await api.get_suite_language()).language;
  out.legal = {};
  for (const doc of ["terms", "privacy", "mentions", "notices"])
    for (const l of ["fr", "en"]) out.legal[`${doc}.${l}`] = (await api.get_legal_document(doc, l)).ok;
  out.paths = (await api.get_about_local_paths()).paths;
  out.donations = (await api.list_crypto_donations()).assets.length;
  document.getElementById("btnAbout").click();
  await new Promise((r) => setTimeout(r, 500));
  out.aboutOpen = document.getElementById("aboutDialog").open;
  out.repoUrl = document.getElementById("aboutRepoUrl").value;
  document.getElementById("aboutDialog").close();
  document.querySelector('.hub-lang-seg[data-lang="en"]').click();
  await new Promise((r) => setTimeout(r, 500));
  out.enTabs = [...document.querySelectorAll(".mode-tab")].map((b) => b.textContent.trim()).join(" | ");
  document.querySelector(`.hub-lang-seg[data-lang="${lang}"]`).click();
  await new Promise((r) => setTimeout(r, 300));
  out.restoredLang = (await api.get_suite_language()).language;
  return JSON.stringify(out, null, 1);
})()
"""

_ERRORS_JS = """
window.__probeErrors = [];
window.addEventListener("error", (e) => window.__probeErrors.push(String(e.message)));
window.addEventListener("unhandledrejection", (e) => window.__probeErrors.push(String(e.reason)));
"""


class ProbeApp(DashboardApp):
    def do_activate(self) -> None:
        super().do_activate()
        self._web = self._window.web
        self._queue = list(TABS)
        GLib.timeout_add(SETTLE_MS, self._start)

    def _start(self) -> bool:
        # boot() restores the saved tab once the bridge is ready: wait until the page has a selected tab
        # and settle once more, or that restore can override the probe's first click.
        self._web.evaluate_javascript(_ERRORS_JS, -1, None, None, None, None, None)
        GLib.timeout_add(SETTLE_MS, self._next)
        return GLib.SOURCE_REMOVE

    def _next(self) -> bool:
        if not self._queue:
            self._web.call_async_javascript_function("return await " + _EXTRA_JS.strip() + ";",
                                                     -1, None, None, None, None, self._extra_done, None)
            return GLib.SOURCE_REMOVE
        tab = self._queue.pop(0)
        self._eval(f'document.querySelector(\'.mode-tab[data-tab="{tab}"]\').click(); "ok"', None)
        GLib.timeout_add(SETTLE_MS, lambda: self._dump(tab))
        return GLib.SOURCE_REMOVE

    def _dump(self, tab: str) -> bool:
        self._eval("document.querySelector('main, body').innerText.replace(/\\n{2,}/g, '\\n')", tab)
        GLib.timeout_add(200, self._next)
        return GLib.SOURCE_REMOVE

    def _extra_done(self, web, res, _data) -> None:
        try:
            text = web.call_async_javascript_function_finish(res).to_string()
        except GLib.Error as exc:
            text = f"<{exc.message}>"
        print(f"===== à propos / légal / langue =====\n{text}\n", flush=True)
        self._eval("JSON.stringify(window.__probeErrors)", "erreurs JS", quit_after=True)

    def _eval(self, js: str, title: str | None, quit_after: bool = False) -> None:
        def done(web, res, _data) -> None:
            try:
                text = web.evaluate_javascript_finish(res).to_string()
            except GLib.Error as exc:
                text = f"<{exc.message}>"
            if title:
                print(f"===== {title} =====\n{text[:1800]}\n", flush=True)
            if quit_after:
                self._window.close()

        self._web.evaluate_javascript(js, -1, None, None, None, done, None)


if __name__ == "__main__":
    sys.exit(ProbeApp().run([sys.argv[0]]))

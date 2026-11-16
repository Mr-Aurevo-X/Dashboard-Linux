# Copyright (c) 2026 Mr-Aurevo-X. All rights reserved.
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

"""Dev check: opens the real window, visits every tab and prints its visible text (and JS errors).

Inside the installed Flatpak (host agent mode):
  flatpak run --filesystem="$PWD" --command=python3 --env=PYTHONPATH=/app/lib io.github.mraurevox.Dashboard tests/ui_probe.py
"""
from __future__ import annotations

import sys

from gi.repository import GLib

from dashboard.shell import DashboardApp

TABS = ("cpu", "gpu", "memory", "fans", "storage", "network", "connections")
SETTLE_MS = 3500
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
        self._web.evaluate_javascript(_ERRORS_JS, -1, None, None, None, None, None)
        return self._next()

    def _next(self) -> bool:
        if not self._queue:
            self._eval("JSON.stringify(window.__probeErrors)", "erreurs JS", quit_after=True)
            return GLib.SOURCE_REMOVE
        tab = self._queue.pop(0)
        self._eval(f'document.querySelector(\'.mode-tab[data-tab="{tab}"]\').click(); "ok"', None)
        GLib.timeout_add(SETTLE_MS, lambda: self._dump(tab))
        return GLib.SOURCE_REMOVE

    def _dump(self, tab: str) -> bool:
        self._eval("document.querySelector('main, body').innerText.replace(/\\n{2,}/g, '\\n')", tab)
        GLib.timeout_add(200, self._next)
        return GLib.SOURCE_REMOVE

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

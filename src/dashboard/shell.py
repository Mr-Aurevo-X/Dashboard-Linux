# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

"""GTK4 + WebKitGTK window hosting ui/, with a `window.pywebview.api` bridge to the sensor agent."""
from __future__ import annotations

import configparser
import json
import os
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path

import gi

gi.require_version("Gdk", "4.0")
gi.require_version("Gtk", "4.0")
gi.require_version("WebKit", "6.0")
from gi.repository import Gdk, Gio, GLib, Gtk, WebKit  # noqa: E402

from dashboard import agent  # noqa: E402
from dashboard.api import Api  # noqa: E402
from dashboard import about_info, diagnostic, prefs, release_notice  # noqa: E402
from dashboard.paths import APP_ID, read_version, ui_dir, user_dir  # noqa: E402

_LOCAL_METHODS = (
    "import_blacklist", "export_diagnostic", "window_minimize", "window_toggle_maximize", "window_close",
    "window_start_drag", "window_start_resize", "get_window_bounds", "set_window_bounds",
    "get_update_check_pref", "set_update_check_pref", "get_suite_language", "set_suite_language",
    "get_reverse_dns_pref", "set_reverse_dns_pref", "check_latest_release", "open_release_page", "get_about_local_paths", "get_legal_document",
    "open_support_url", "list_crypto_donations", "copy_crypto_address", "copy_repo_url", "copy_about_path",
)
# Only the shell calls these: the page goes through import_blacklist / export_diagnostic and their file dialogs.
_AGENT_METHODS = tuple(sorted(Api.METHODS - {"import_blacklist_text", "diagnostic_report"}))
_EDGES = {
    "top": Gdk.SurfaceEdge.NORTH, "bottom": Gdk.SurfaceEdge.SOUTH,
    "left": Gdk.SurfaceEdge.WEST, "right": Gdk.SurfaceEdge.EAST,
    "top-left": Gdk.SurfaceEdge.NORTH_WEST, "top-right": Gdk.SurfaceEdge.NORTH_EAST,
    "bottom-left": Gdk.SurfaceEdge.SOUTH_WEST, "bottom-right": Gdk.SurfaceEdge.SOUTH_EAST,
}
_BACKGROUND = "#030304"
_RESTART_DELAY_MS = 1000
_BLACKLIST_MAX_BYTES = 16 * 1024 * 1024
_DIAGNOSTIC_MAX_BYTES = 8 * 1024 * 1024
_FAST_CRASH_S = 5.0
# The file dialogs are drawn by GTK, not by the page: they follow the saved language.
_DIALOG_TEXT = {
    "fr": {
        "import": "Importer une liste d'IP", "ip_lists": "Listes d'IP (*.txt, *.list, *.csv)", "all_files": "Tous les fichiers",
        "export": "Exporter un diagnostic", "json": "Diagnostic JSON (*.json)",
    },
    "en": {
        "import": "Import an IP list", "ip_lists": "IP lists (*.txt, *.list, *.csv)", "all_files": "All files",
        "export": "Export a diagnostic", "json": "JSON diagnostic (*.json)",
    },
}
_MAX_FAST_CRASHES = 3

# Defined before the page scripts run, so app.js boots immediately like under pywebview.
_BRIDGE_JS = """
(() => {
  const pending = new Map();
  let seq = 0;
  // Every tab polls again only once its previous call settled: never leave a call hanging.
  // A file dialog waits for the user: give it ten minutes instead of thirty seconds.
  const slow = new Set(["import_blacklist", "export_diagnostic"]);
  const call = (method, args) => new Promise((resolve) => {
    const id = ++seq;
    const timer = setTimeout(() => {
      pending.delete(id);
      resolve({ ok: false, error: "délai dépassé" });
    }, slow.has(method) ? 600000 : 30000);
    pending.set(id, (result) => { clearTimeout(timer); resolve(result); });
    window.webkit.messageHandlers.dashboard.postMessage(JSON.stringify({ id, method, args }));
  });
  const api = {};
  for (const m of __METHODS__) api[m] = (...args) => call(m, args);
  Object.defineProperty(window, "__dashboardReply", {
    value: (msg) => {
      const done = pending.get(msg.id);
      if (done) { pending.delete(msg.id); done(msg.result); }
    },
  });
  window.pywebview = Object.freeze({ api: Object.freeze(api) });
  const ready = () => window.dispatchEvent(new Event("pywebviewready"));
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", ready, { once: true });
  else ready();
})();
"""


_CSS = f"""
.dashboard-nobar {{ min-height: 0; padding: 0; margin: 0; border: none; background: none; box-shadow: none; }}
window.dashboard-window, window.dashboard-window > .titlebar {{ background-color: {_BACKGROUND}; }}
"""


def _install_css() -> None:
    display = Gdk.Display.get_default()
    if display is None:
        return
    provider = Gtk.CssProvider()
    provider.load_from_string(_CSS)
    Gtk.StyleContext.add_provider_for_display(display, provider, Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)


def _flatpak_app_path() -> str | None:
    info = Path("/.flatpak-info")
    if not info.is_file():
        return None
    cfg = configparser.ConfigParser(interpolation=None)
    try:
        cfg.read(info, encoding="utf-8")
        return cfg.get("Instance", "app-path")
    except (OSError, configparser.Error):
        return None


def _host_python_ok() -> bool:
    try:
        rc = subprocess.run(
            ["flatpak-spawn", "--host", "python3", "-c", "import sys; sys.exit(sys.version_info < (3, 10))"],
            stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=10, check=False,
        ).returncode
    except (OSError, subprocess.SubprocessError):
        return False
    return rc == 0


def _agent_commands() -> list[list[str]]:
    """Preferred command first. Under Flatpak the host agent sees every process; the sandboxed one only its own."""
    local = [sys.executable, "-I", str(Path(agent.__file__).resolve())]
    app_path = _flatpak_app_path()
    if app_path and shutil.which("flatpak-spawn") and _host_python_ok():
        host = [
            "flatpak-spawn", "--host", "--watch-bus",
            f"--env=DASHBOARD_USER_DIR={user_dir()}", "--env=PYTHONDONTWRITEBYTECODE=1",
            "python3", "-I", f"{app_path}/lib/dashboard/agent.py",
        ]
        return [host, local]
    return [local]


class AgentLink:
    """Runs the agent and relays JSON lines; restarts it if it dies, falling back to the next command."""

    def __init__(self, on_reply) -> None:
        self._on_reply = on_reply
        self._commands = _agent_commands()
        self._fast_crashes = 0
        self._proc: Gio.Subprocess | None = None
        self._stdin: Gio.OutputStream | None = None
        self._pending: set[int] = set()
        self._started = 0.0
        self._closing = False

    @property
    def mode(self) -> str:
        return "hôte" if self._commands[0][0] == "flatpak-spawn" else "local"

    def start(self) -> None:
        launcher = Gio.SubprocessLauncher.new(Gio.SubprocessFlags.STDIN_PIPE | Gio.SubprocessFlags.STDOUT_PIPE)
        launcher.setenv("DASHBOARD_USER_DIR", str(user_dir()), True)
        launcher.setenv("PYTHONDONTWRITEBYTECODE", "1", True)
        self._started = time.monotonic()
        self._proc = launcher.spawnv(self._commands[0])
        self._stdin = self._proc.get_stdin_pipe()
        stdout = Gio.DataInputStream.new(self._proc.get_stdout_pipe())
        stdout.set_buffer_size(1 << 20)
        self._read(stdout, self._proc)

    def _read(self, stream: Gio.DataInputStream, proc: Gio.Subprocess) -> None:
        stream.read_line_async(GLib.PRIORITY_DEFAULT, None, self._on_read, proc)

    def _on_read(self, stream: Gio.DataInputStream, res: Gio.AsyncResult, proc: Gio.Subprocess) -> None:
        if self._closing:
            return
        try:
            raw, _length = stream.read_line_finish_utf8(res)
        except GLib.Error:
            proc.force_exit()
            raw = None
        if raw is None:
            self._on_exit(proc)
            return
        try:
            msg = json.loads(raw)
        except ValueError:
            msg = None
        if isinstance(msg, dict) and isinstance(msg.get("id"), int) and "result" in msg:
            self._pending.discard(msg["id"])
            self._on_reply(msg["id"], msg["result"])
        self._read(stream, proc)

    def _on_exit(self, proc: Gio.Subprocess) -> None:
        if self._closing or proc is not self._proc:
            return
        self._stdin = None
        for req_id in sorted(self._pending):
            self._on_reply(req_id, {"ok": False, "error": "agent redémarré"})
        self._pending.clear()
        if time.monotonic() - self._started < _FAST_CRASH_S:
            self._fast_crashes += 1
            if self._fast_crashes >= _MAX_FAST_CRASHES and len(self._commands) > 1:
                self._commands.pop(0)
                self._fast_crashes = 0
        else:
            self._fast_crashes = 0
        GLib.timeout_add(_RESTART_DELAY_MS, self._restart)

    def _restart(self) -> bool:
        if not self._closing:
            self.start()
        return GLib.SOURCE_REMOVE

    def send(self, req_id: int, method: str, args: list) -> None:
        if self._stdin is None:
            self._on_reply(req_id, {"ok": False, "error": "agent en cours de redémarrage"})
            return
        line = json.dumps({"id": req_id, "method": method, "args": args}) + "\n"
        try:
            self._stdin.write_all(line.encode("utf-8"), None)
        except GLib.Error as exc:
            self._on_reply(req_id, {"ok": False, "error": exc.message})
            return
        self._pending.add(req_id)

    def close(self) -> None:
        self._closing = True
        if self._stdin is not None:
            try:
                self._stdin.close(None)
            except GLib.Error:
                pass
        if self._proc is not None:
            self._proc.force_exit()


class DashboardWindow(Gtk.ApplicationWindow):
    def __init__(self, app: Gtk.Application) -> None:
        super().__init__(application=app, title=f"Dashboard {read_version()}")
        self.set_icon_name(APP_ID)
        self.set_default_size(1080, 720)
        self.set_size_request(720, 520)
        # Hidden titlebar: keeps client-side shadows and native resize borders, the HTML draws its own bar.
        # Themes such as Breeze give .titlebar a min-height and background, hence the CSS reset too.
        bar = Gtk.Box(visible=False)
        bar.add_css_class("dashboard-nobar")
        self.set_titlebar(bar)
        self.add_css_class("dashboard-window")
        _install_css()
        self._press: tuple[Gdk.Device, int, float, float, int] | None = None

        capture = Gtk.EventControllerLegacy()
        capture.set_propagation_phase(Gtk.PropagationPhase.CAPTURE)
        capture.connect("event", self._on_event)
        self.add_controller(capture)

        ucm = WebKit.UserContentManager()
        methods = json.dumps(list(_AGENT_METHODS) + list(_LOCAL_METHODS))
        ucm.add_script(WebKit.UserScript.new(
            _BRIDGE_JS.replace("__METHODS__", methods),
            WebKit.UserContentInjectedFrames.TOP_FRAME, WebKit.UserScriptInjectionTime.START, None, None,
        ))
        ucm.register_script_message_handler("dashboard", None)
        ucm.connect("script-message-received::dashboard", self._on_message)

        data = user_dir() / "webkit"
        session = WebKit.NetworkSession.new(str(data / "data"), str(data / "cache"))
        self.web = WebKit.WebView(user_content_manager=ucm, network_session=session)
        settings = self.web.get_settings()
        devtools = os.environ.get("DASHBOARD_DEVTOOLS") == "1"
        settings.set_enable_developer_extras(devtools)
        settings.set_enable_back_forward_navigation_gestures(False)
        rgba = Gdk.RGBA()
        rgba.parse(_BACKGROUND)
        self.web.set_background_color(rgba)
        self.web.connect("decide-policy", self._on_policy)
        if not devtools:
            self.web.connect("context-menu", lambda *_: True)
        self.set_child(self.web)

        # Agent replies the shell handles before the page sees them, by request id.
        self._after: dict[int, object] = {}
        self.agent = AgentLink(self._reply)
        self.agent.start()
        self.connect("close-request", self._on_close)
        self.web.load_uri((ui_dir() / "index.html").as_uri())

    # --- bridge -------------------------------------------------------------------------------------------

    def _reply(self, req_id: int, result) -> None:
        after = self._after.pop(req_id, None)
        if after is not None:
            after(result)
            return
        # ASCII-only JSON is a valid JS expression (no raw U+2028/U+2029); NaN/Infinity are JS literals too.
        payload = json.dumps({"id": req_id, "result": result})
        self.web.evaluate_javascript(f"window.__dashboardReply({payload})", -1, None, None, None, None, None)

    def _on_message(self, _ucm, value) -> None:
        try:
            msg = json.loads(value.to_string())
            req_id, method, args = int(msg["id"]), str(msg["method"]), list(msg.get("args") or [])
        except (ValueError, KeyError, TypeError):
            return
        if method in _AGENT_METHODS:
            self.agent.send(req_id, method, prefs.agent_args(method, args))
        elif method in _LOCAL_METHODS:
            try:
                result = getattr(self, f"_local_{method}")(req_id, *args)
            except (TypeError, ValueError) as exc:
                result = {"ok": False, "error": str(exc)}
            if result is not None:
                self._reply(req_id, result)
        else:
            self._reply(req_id, {"ok": False, "error": f"méthode inconnue : {method}"})

    def _on_policy(self, _web, decision, kind) -> bool:
        if kind != WebKit.PolicyDecisionType.NAVIGATION_ACTION and kind != WebKit.PolicyDecisionType.NEW_WINDOW_ACTION:
            return False
        uri = decision.get_navigation_action().get_request().get_uri()
        if kind == WebKit.PolicyDecisionType.NAVIGATION_ACTION and uri.startswith(ui_dir().as_uri() + "/"):
            return False
        decision.ignore()
        if uri.startswith("https://"):
            Gtk.UriLauncher.new(uri).launch(self, None, None, None)
        return True

    def _on_close(self, _win) -> bool:
        self.agent.close()
        return False

    # --- window chrome ------------------------------------------------------------------------------------

    def _on_event(self, ctrl: Gtk.EventControllerLegacy, _event) -> bool:
        # PyGObject does not always marshal the GdkEvent argument of this signal.
        event = ctrl.get_current_event()
        if event is None:
            return False
        kind = event.get_event_type()
        if kind == Gdk.EventType.BUTTON_PRESS:
            ok, x, y = event.get_position()
            if ok:
                self._press = (event.get_device(), event.get_button(), x, y, event.get_time())
        elif kind == Gdk.EventType.BUTTON_RELEASE:
            self._press = None
        return False

    def _toplevel(self) -> Gdk.Toplevel | None:
        surface = self.get_surface()
        return surface if isinstance(surface, Gdk.Toplevel) else None

    def _copy_text(self, text: str) -> None:
        self.get_display().get_clipboard().set(text)

    def _open_https(self, url: str) -> None:
        Gtk.UriLauncher.new(url).launch(self, None, None, None)

    def _local_get_update_check_pref(self, _req_id: int) -> dict:
        return release_notice.pref_view()

    def _local_set_update_check_pref(self, _req_id: int, enabled: bool = True) -> dict:
        return release_notice.set_pref(bool(enabled))

    def _local_get_reverse_dns_pref(self, _req_id: int) -> dict:
        return prefs.reverse_dns_view()

    def _local_set_reverse_dns_pref(self, _req_id: int, enabled: bool = False) -> dict:
        return prefs.set_reverse_dns(enabled is True)

    def _local_get_suite_language(self, _req_id: int) -> dict:
        return {"ok": True, "language": prefs.language()}

    def _local_set_suite_language(self, _req_id: int, language: str = "fr") -> dict:
        return prefs.set_language(language)

    def _local_check_latest_release(self, req_id: int) -> None:
        # urlopen blocks up to its timeout (plus DNS): run it off the GTK main loop, reply from an idle callback.
        def work() -> None:
            try:
                result = release_notice.check_latest()
            except Exception as exc:  # noqa: BLE001
                result = {"ok": False, "updateAvailable": False, "error": str(exc)}
            GLib.idle_add(self._reply_once, req_id, result)

        threading.Thread(target=work, name="release-check", daemon=True).start()
        return None

    def _reply_once(self, req_id: int, result: dict) -> bool:
        self._reply(req_id, result)
        return GLib.SOURCE_REMOVE

    def _local_open_release_page(self, _req_id: int, url: str = "") -> dict:
        result = release_notice.validate_release_url(url)
        if result.get("ok"):
            self._open_https(result["url"])
        return result

    def _local_get_about_local_paths(self, _req_id: int) -> dict:
        return about_info.local_paths()

    def _local_get_legal_document(self, _req_id: int, name: str = "", lang: str = "") -> dict:
        return about_info.legal_document(name, lang)

    def _local_open_support_url(self, _req_id: int, kind: str = "") -> dict:
        result = about_info.validate_support_url(kind)
        if result.get("ok"):
            self._open_https(result["url"])
        return result

    def _local_list_crypto_donations(self, _req_id: int) -> dict:
        return about_info.list_donations()

    def _local_copy_crypto_address(self, _req_id: int, asset_id: str = "") -> dict:
        result = about_info.donation_address(asset_id)
        if result.get("ok"):
            self._copy_text(result["address"])
        return result

    def _local_copy_repo_url(self, _req_id: int) -> dict:
        result = about_info.repo_url()
        if result.get("ok"):
            self._copy_text(result["url"])
        return result

    def _local_copy_about_path(self, _req_id: int, path_id: str = "") -> dict:
        result = about_info.about_path(path_id)
        if result.get("ok"):
            self._copy_text(result["path"])
        return result

    def _local_window_minimize(self, _req_id: int) -> dict:
        self.minimize()
        return {"ok": True}

    def _local_window_toggle_maximize(self, _req_id: int) -> dict:
        if self.is_maximized():
            self.unmaximize()
        else:
            self.maximize()
        return {"ok": True}

    def _local_window_close(self, _req_id: int) -> dict:
        self.close()
        return {"ok": True}

    def _local_window_start_drag(self, _req_id: int) -> dict:
        top = self._toplevel()
        if top is None or self._press is None:
            return {"ok": False, "error": "aucun clic en cours"}
        device, button, x, y, stamp = self._press
        self._press = None
        top.begin_move(device, button, x, y, stamp)
        return {"ok": True}

    def _local_window_start_resize(self, _req_id: int, edge: str = "right") -> dict:
        top = self._toplevel()
        surface_edge = _EDGES.get(str(edge).strip().lower().replace("_", "-"))
        if top is None or surface_edge is None or self._press is None:
            return {"ok": False, "error": f"redimensionnement impossible ({edge})"}
        device, button, x, y, stamp = self._press
        self._press = None
        top.begin_resize(surface_edge, device, button, x, y, stamp)
        return {"ok": True}

    def _local_get_window_bounds(self, _req_id: int) -> dict:
        # Wayland never exposes the window position: the UI falls back to window_start_resize.
        return {"ok": False, "error": "position de fenêtre indisponible"}

    def _local_set_window_bounds(self, _req_id: int, *_bounds) -> dict:
        return {"ok": False, "error": "position de fenêtre indisponible"}

    def _local_import_blacklist(self, req_id: int) -> dict | None:
        text = _DIALOG_TEXT[prefs.language()]
        dialog = Gtk.FileDialog(title=text["import"], modal=True)
        lists = Gtk.FileFilter(name=text["ip_lists"])
        for pattern in ("*.txt", "*.list", "*.csv"):
            lists.add_pattern(pattern)
        every = Gtk.FileFilter(name=text["all_files"])
        every.add_pattern("*")
        filters = Gio.ListStore.new(Gtk.FileFilter)
        filters.append(lists)
        filters.append(every)
        dialog.set_filters(filters)
        dialog.open(self, None, self._on_blacklist_picked, req_id)
        return None

    def _on_blacklist_picked(self, dialog: Gtk.FileDialog, res: Gio.AsyncResult, req_id: int) -> None:
        try:
            file = dialog.open_finish(res)
        except GLib.Error:
            self._reply(req_id, {"ok": False, "cancelled": True})
            return
        try:
            size = file.query_info(Gio.FILE_ATTRIBUTE_STANDARD_SIZE, Gio.FileQueryInfoFlags.NONE, None).get_size()
        except GLib.Error as exc:
            self._reply(req_id, {"ok": False, "error": exc.message})
            return
        if size > _BLACKLIST_MAX_BYTES:
            self._reply(req_id, {"ok": False, "error": "fichier trop volumineux (16 Mo max)"})
            return
        file.load_contents_async(None, self._on_blacklist_loaded, req_id)

    def _on_blacklist_loaded(self, file: Gio.File, res: Gio.AsyncResult, req_id: int) -> None:
        try:
            _ok, data, _etag = file.load_contents_finish(res)
        except GLib.Error as exc:
            self._reply(req_id, {"ok": False, "error": exc.message})
            return
        self.agent.send(req_id, "import_blacklist_text", [bytes(data).decode("utf-8", errors="ignore")])


    def _local_export_diagnostic(self, req_id: int) -> dict | None:
        text = _DIALOG_TEXT[prefs.language()]
        dialog = Gtk.FileDialog(title=text["export"], modal=True, initial_name=diagnostic.default_name())
        reports = Gtk.FileFilter(name=text["json"])
        reports.add_pattern("*.json")
        filters = Gio.ListStore.new(Gtk.FileFilter)
        filters.append(reports)
        dialog.set_filters(filters)
        dialog.save(self, None, self._on_diagnostic_picked, req_id)
        return None

    def _on_diagnostic_picked(self, dialog: Gtk.FileDialog, res: Gio.AsyncResult, req_id: int) -> None:
        try:
            file = dialog.save_finish(res)
        except GLib.Error:
            self._reply(req_id, {"ok": False, "cancelled": True})
            return
        if file is None:
            self._reply(req_id, {"ok": False, "cancelled": True})
            return
        self._after[req_id] = lambda result: self._write_diagnostic(req_id, file, result)
        self.agent.send(req_id, "diagnostic_report", [])

    def _write_diagnostic(self, req_id: int, file: Gio.File, result) -> None:
        if not isinstance(result, dict) or not result.get("ok") or not isinstance(result.get("report"), dict):
            error = result.get("error") if isinstance(result, dict) else ""
            self._reply(req_id, {"ok": False, "error": error or "rapport indisponible"})
            return
        data = json.dumps(result["report"], ensure_ascii=False, indent=2, default=str).encode("utf-8")
        if len(data) > _DIAGNOSTIC_MAX_BYTES:
            self._reply(req_id, {"ok": False, "error": "rapport trop volumineux"})
            return
        try:
            file.replace_contents(data, None, False, Gio.FileCreateFlags.REPLACE_DESTINATION, None)
        except GLib.Error as exc:
            self._reply(req_id, {"ok": False, "error": exc.message})
            return
        launcher = getattr(Gtk, "FileLauncher", None)
        if launcher is not None:
            try:
                launcher.new(file).open_containing_folder(self, None, None, None)
            except (GLib.Error, TypeError):
                pass
        self._reply(req_id, {
            "ok": True, "path": file.get_path() or file.get_uri(), "bytes": len(data),
            "sensors": result.get("sensors", 0), "gpus": result.get("gpus", 0), "fans": result.get("fans", 0),
        })


class DashboardApp(Gtk.Application):
    def __init__(self) -> None:
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.DEFAULT_FLAGS)
        self._window: DashboardWindow | None = None

    def do_activate(self) -> None:
        if self._window is None:
            self._window = DashboardWindow(self)
        self._window.present()


def main() -> int:
    GLib.set_prgname(APP_ID)
    GLib.set_application_name("Dashboard")
    return DashboardApp().run(sys.argv)

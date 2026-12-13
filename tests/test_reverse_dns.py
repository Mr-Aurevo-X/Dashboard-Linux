# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

"""Reverse DNS (host names) is opt-in: off by default, off for old settings, and no lookup at all while off."""
from __future__ import annotations

import ast
import inspect
import json
import os
import socket
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from dashboard import connmon, netlink, prefs
from dashboard.api import Api
from dashboard.paths import geo_dir

_ROOT = Path(__file__).resolve().parents[1]


def _row(rip: str, rport: int = 443) -> dict:
    return {"state": "ESTABLISHED", "local_ip": "192.168.1.10", "local_port": 50000, "remote_ip": rip,
            "remote_port": rport, "uid": 1000, "inode": 0, "rx": 10, "tx": 10}


def _fake_sockets(proto: int) -> list[dict]:
    return [_row("8.8.8.8"), _row("1.1.1.1")] if proto == socket.IPPROTO_TCP else []


class _UserDir:
    def __init__(self, settings: dict | None = None) -> None:
        self.settings = settings

    def __enter__(self) -> Path:
        self._tmp = tempfile.TemporaryDirectory()
        path = Path(self._tmp.name)
        if self.settings is not None:
            (path / "settings.json").write_text(json.dumps(self.settings), encoding="utf-8")
        self._env = mock.patch.dict(os.environ, {"DASHBOARD_USER_DIR": str(path)})
        self._env.start()
        return path

    def __exit__(self, *exc) -> None:
        self._env.stop()
        self._tmp.cleanup()


class ReverseDnsPrefTests(unittest.TestCase):
    def test_off_by_default(self) -> None:
        with _UserDir():
            self.assertFalse(prefs.reverse_dns_enabled())
            view = prefs.reverse_dns_view()
            self.assertFalse(view["reverseDns"])
            self.assertFalse(view["set"])

    def test_existing_settings_that_never_set_it_are_off(self) -> None:
        with _UserDir({"language": "en", "checkGithubUpdates": True}):
            self.assertFalse(prefs.reverse_dns_enabled())

    def test_only_a_real_true_turns_it_on(self) -> None:
        for value in ("true", 1, "1", None, False):
            with _UserDir({"reverseDns": value}):
                self.assertFalse(prefs.reverse_dns_enabled(), value)
        with _UserDir():
            prefs.set_reverse_dns(True)
            self.assertTrue(prefs.reverse_dns_enabled())
            prefs.set_reverse_dns(False)
            self.assertFalse(prefs.reverse_dns_enabled())

    def test_shell_forces_conn_stats_to_the_saved_setting(self) -> None:
        with _UserDir():
            self.assertEqual(prefs.agent_args("conn_stats", [True]), [False])
            self.assertEqual(prefs.agent_args("net_stats", [True]), [True])
            prefs.set_reverse_dns(True)
            self.assertEqual(prefs.agent_args("conn_stats", []), [True])

    def test_shell_routes_agent_calls_through_agent_args(self) -> None:
        tree = ast.parse((_ROOT / "src" / "dashboard" / "shell.py").read_text(encoding="utf-8"))
        sends = [n for n in ast.walk(tree) if isinstance(n, ast.Call) and getattr(n.func, "attr", "") == "send"
                 and getattr(getattr(n.func, "value", None), "attr", "") == "agent"]
        forwarded = [ast.unparse(n) for n in sends if "method, " in ast.unparse(n)]
        self.assertEqual(len(forwarded), 1, "one generic forward of UI calls to the agent")
        self.assertIn("prefs.agent_args(method, args)", forwarded[0])
        self.assertTrue(all("conn_stats" not in ast.unparse(n) for n in sends))

    def test_ui_default_is_unchecked(self) -> None:
        html = (_ROOT / "ui" / "index.html").read_text(encoding="utf-8")
        tag = html[html.index('id="cxRdns"') - 40: html.index('id="cxRdns"') + 80]
        self.assertNotIn("checked", tag)
        self.assertIn("sends the IP addresses of your connections to your DNS server",
                      (_ROOT / "ui" / "i18n.js").read_text(encoding="utf-8"))


class NoLookupWhileOffTests(unittest.TestCase):
    def _monitor(self, tmp: str) -> connmon.ConnectionMonitor:
        return connmon.ConnectionMonitor(geo_dir(), Path(tmp) / "bl.txt")

    def test_defaults_are_off(self) -> None:
        self.assertIs(inspect.signature(Api.conn_stats).parameters["resolve"].default, False)
        self.assertIs(inspect.signature(connmon.ConnectionMonitor.stats).parameters["resolve"].default, False)

    def test_no_dns_lookup_while_off(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(netlink, "sockets", _fake_sockets), \
                mock.patch("socket.gethostbyaddr", side_effect=AssertionError("reverse DNS while off")) as lookup, \
                mock.patch("socket.getnameinfo", side_effect=AssertionError("reverse DNS while off")):
            mon = self._monitor(tmp)
            for _ in range(3):
                res = mon.stats()
                res = mon.stats(resolve=False)
            mon.rdns._pool.shutdown(wait=True)  # noqa: SLF001 — nothing may have been queued either
        lookup.assert_not_called()
        self.assertTrue(res["connections"])
        self.assertTrue(all(c["host"] == "" for c in res["connections"]))

    def test_lookup_happens_once_turned_on(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, \
                mock.patch.object(netlink, "sockets", _fake_sockets), \
                mock.patch("socket.gethostbyaddr", return_value=("dns.google", [], ["8.8.8.8"])) as lookup:
            mon = self._monitor(tmp)
            mon.stats(resolve=True)
            mon.rdns._pool.shutdown(wait=True)  # noqa: SLF001
            time.sleep(0)
            res = mon.stats(resolve=True)
        self.assertTrue(lookup.called)
        self.assertIn("dns.google", {c["host"] for c in res["connections"]})


if __name__ == "__main__":
    unittest.main()

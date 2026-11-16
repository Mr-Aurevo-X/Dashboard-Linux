# Copyright (c) 2026 Mr-Aurevo-X. All rights reserved.
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from dashboard import connmon, drives, procs
from dashboard.api import Api

_AGENT = Path(__file__).resolve().parents[1] / "src" / "dashboard" / "agent.py"


class HealthTests(unittest.TestCase):
    def test_nvme_levels(self) -> None:
        h = drives._nvme_health({"percent_used": 3, "total_data_written": 10**12}, {"SmartPowerOnHours": 1200})
        self.assertEqual((h["level"], h["life"], h["hours"]), ("good", 97, 1200))
        self.assertEqual(drives._nvme_health({"percent_used": 85}, {})["level"], "warn")
        self.assertEqual(drives._nvme_health({"percent_used": 1}, {"SmartCriticalWarning": 4})["level"], "crit")

    def test_ata_needs_known_attrs(self) -> None:
        self.assertIsNone(drives._ata_health([(9, "", 0, 100, 100, 0, 5, 1, {})]))
        attrs = [(5, "", 0, 100, 100, 0, 2, 0, {}), (9, "", 0, 100, 100, 0, 3_600_000, 2, {}), (194, "", 0, 100, 100, 0, 0, 0, {})]
        health = drives._ata_health(attrs)
        assert health is not None
        self.assertEqual(health["level"], "warn")
        self.assertEqual(health["hours"], 1)


class BlacklistTests(unittest.TestCase):
    def test_import_and_match(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            bl = connmon.Blacklist(Path(tmp) / "bl.txt")
            self.assertEqual(bl.import_text("# comment\n1.2.3.4\n10.0.0.0/8 # lan\nnot-an-ip\n2001:db8::/32\n"), 3)
            self.assertTrue(bl.contains("1.2.3.4"))
            self.assertTrue(bl.contains("10.20.30.40"))
            self.assertTrue(bl.contains("2001:db8::1"))
            self.assertFalse(bl.contains("8.8.8.8"))
            bl.clear()
            self.assertEqual(bl.count, 0)
            self.assertFalse(bl.contains("1.2.3.4"))


class ProcessTests(unittest.TestCase):
    def test_self_is_listed_and_protected(self) -> None:
        plist = procs.ProcessSampler().sample()
        me = next(p for p in plist if p["pid"] == os.getpid())
        self.assertTrue(me["working_set"] > 0)
        self.assertTrue(procs.is_protected(1, "systemd", 0))
        self.assertTrue(procs.is_protected(os.getppid(), "anything", 0))
        self.assertFalse(procs.terminate(1, "systemd")["ok"])


class ApiShapeTests(unittest.TestCase):
    def test_sys_stats_shape(self) -> None:
        api = Api()
        api.sys_stats("cpu")
        res = api.sys_stats("cpu")
        self.assertTrue(res["ok"], res.get("error"))
        for key in ("cpu", "mem", "gpu", "sensors", "top_cpu"):
            self.assertIn(key, res)
        self.assertIn("status", res["sensors"])
        for gpu in res["gpu"]["gpus"]:
            self.assertNotIn("sensors", gpu)

    def test_open_drive_rejects_unknown_path(self) -> None:
        self.assertFalse(Api().open_drive("/definitely/not/mounted")["ok"])


class AgentProtocolTests(unittest.TestCase):
    def test_whitelist_and_replies(self) -> None:
        lines = [
            {"id": 1, "method": "get_version"},
            {"id": 2, "method": "__init__"},
            {"id": 3, "method": "system_info", "args": "not-a-list"},
        ]
        stdin = "".join(json.dumps(m) + "\n" for m in lines) + "garbage\n"
        out = subprocess.run([sys.executable, str(_AGENT)], input=stdin, capture_output=True, text=True, timeout=60, check=True)
        replies = {m.get("id"): m for m in map(json.loads, out.stdout.splitlines())}
        self.assertTrue(replies[None]["ready"])
        self.assertTrue(replies[1]["result"]["ok"])
        self.assertFalse(replies[2]["result"]["ok"])
        self.assertFalse(replies[3]["result"]["ok"])


if __name__ == "__main__":
    unittest.main()

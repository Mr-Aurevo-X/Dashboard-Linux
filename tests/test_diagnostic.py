# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

"""Hardware diagnostic on a fake sysfs tree: what goes in, and what never does."""

import json
import re
import tempfile
import unittest
from pathlib import Path

from dashboard import diagnostic


def _write(base: Path, files: dict[str, str]) -> None:
    for rel, text in files.items():
        path = base / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


class DiagnosticTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        root = Path(self._tmp.name)
        self.dmi, self.hwmon, self.drm = root / "dmi", root / "hwmon", root / "drm"
        self.os_release = root / "os-release"
        _write(self.dmi, {
            "sys_vendor": "LENOVO\n", "product_name": "82JW\n", "board_name": "LNVNB161216\n",
            "product_serial": "PF2ABCDE\n", "product_uuid": "0000-1111\n", "board_serial": "XYZ123\n",
        })
        _write(self.hwmon, {
            "hwmon0/name": "k10temp\n", "hwmon0/temp1_input": "48250\n", "hwmon0/temp1_label": "Tctl\n",
            "hwmon0/uevent": "should not be read\n",
            "hwmon1/name": "thinkpad\n", "hwmon1/fan1_input": "2900\n", "hwmon1/pwm1": "128\n",
        })
        _write(self.drm, {
            "card1/device/vendor": "0x1002\n", "card1/device/mem_info_vram_total": "536870912\n",
            "card1/device/mem_info_gtt_total": "8589934592\n", "card1/device/mem_info_gtt_used": "104857600\n",
            "card1/device/unique_id": "deadbeefcafe\n", "card1/device/serial_number": "SN-0001\n",
            "card1/device/hwmon/hwmon5/name": "amdgpu\n",
            "card1-eDP-1/status": "connected\n",
        })
        _write(root, {"os-release": 'PRETTY_NAME="Fedora Linux 41"\nID=fedora\nVERSION_ID=41\nHOME_URL="x"\n'})

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def _build(self, **extra) -> dict:
        args = dict(
            version="0.8.4", hw_status={"status": "ready", "error": "", "hint": ""},
            sensors=[{"id": "/k10temp/temp1", "name": "Tctl", "value": 48.25}],
            nvml={"loaded": False, "init": False, "count": 0}, published_gpus=[{"name": "AMD Radeon"}],
            fans=[{"name": "Fan #1", "rpm": 2900.0}], battery={"state": "ac", "health": 91, "percent": 80},
            hidden=[], now=0, dmi=self.dmi, hwmon=self.hwmon, drm=self.drm, os_release=self.os_release,
        )
        args.update(extra)
        return diagnostic.build(**args)

    def test_machine_keeps_the_model_and_drops_serials(self) -> None:
        machine = self._build()["machine"]
        self.assertEqual(machine, {"sys_vendor": "LENOVO", "product_name": "82JW", "board_name": "LNVNB161216"})

    def test_report_never_carries_serials_or_unique_ids(self) -> None:
        text = json.dumps(self._build())
        for secret in ("PF2ABCDE", "0000-1111", "XYZ123", "deadbeefcafe", "SN-0001"):
            self.assertNotIn(secret, text)

    def test_raw_hwmon_chips_and_drm_cards(self) -> None:
        report = self._build()
        chips = {c["name"]: c for c in report["hwmon"]["chips"]}
        self.assertEqual(chips["k10temp"]["files"], {"temp1_input": "48250", "temp1_label": "Tctl"})
        self.assertEqual(chips["thinkpad"]["files"], {"fan1_input": "2900", "pwm1": "128"})
        self.assertEqual([c["card"] for c in report["drm_cards"]], ["card1"])
        card = report["drm_cards"][0]
        self.assertEqual(card["hwmon"], "amdgpu")
        self.assertEqual(card["files"]["mem_info_gtt_total"], "8589934592")

    def test_report_shape(self) -> None:
        report = self._build()
        self.assertEqual(report["schema"], diagnostic.SCHEMA)
        self.assertEqual(report["platform"], "linux")
        self.assertEqual(report["created_utc"], "1970-01-01T00:00:00Z")
        self.assertEqual(report["system"]["PRETTY_NAME"], "Fedora Linux 41")
        self.assertNotIn("HOME_URL", report["system"])
        self.assertEqual(report["battery"], {"present": True, "state": "ac", "chemistry": None, "design_mwh": None,
                                             "full_mwh": None, "health": 91, "cycles": None})
        self.assertEqual(self._build(battery=None)["battery"], {"present": False})
        self.assertEqual(report["hwmon"]["sensor_count"], 1)
        self.assertEqual(report["published"]["fans"][0]["rpm"], 2900.0)
        json.dumps(report)

    def test_scrub_replaces_names_in_keys_and_values(self) -> None:
        hidden = ["/home/testuser", "testuser", "mypc"]
        out = diagnostic.scrub({"path": "/home/TestUser/x", "MYPC-fan": ["on mypc", 3]}, hidden)
        self.assertEqual(out, {"path": "<redacted>/x", "<redacted>-fan": ["on <redacted>", 3]})
        report = self._build(sensors=[{"name": "testuser sensor"}], hidden=hidden)
        self.assertNotIn("testuser", json.dumps(report).lower())

    def test_secrets_longest_first_and_short_ones_dropped(self) -> None:
        found = diagnostic.secrets({"USER": "bob", "LOGNAME": "bob", "HOME": "/home/bob/", "XDG": "x"})
        self.assertIn("/home/bob", found)
        self.assertIn("bob", found)
        self.assertLess(found.index("/home/bob"), found.index("bob"))
        self.assertTrue(all(len(s) >= 3 for s in found))
        self.assertEqual(found, sorted(found, key=len, reverse=True))

    def test_missing_sysfs_gives_empty_sections(self) -> None:
        nowhere = Path(self._tmp.name) / "absent"
        report = self._build(dmi=nowhere, hwmon=nowhere, drm=nowhere, os_release=nowhere)
        self.assertEqual(report["machine"], {})
        self.assertEqual(report["hwmon"]["chips"], [])
        self.assertEqual(report["drm_cards"], [])

    def test_default_name(self) -> None:
        self.assertRegex(diagnostic.default_name(), r"^Dashboard-diagnostic-\d{8}-\d{6}\.json$")


if __name__ == "__main__":
    unittest.main()

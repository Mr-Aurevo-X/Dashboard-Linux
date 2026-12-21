# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

"""Sensor readers on fake sysfs trees, netlink parsing, connection filtering, agent and bridge contracts."""

import ast
import json
import re
import socket
import struct
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from dashboard import about_info, battery, connmon, hwsensors, netlink, parse
from dashboard.api import Api
from dashboard.paths import geo_dir

_ROOT = Path(__file__).resolve().parents[1]
_AGENT = _ROOT / "src" / "dashboard" / "agent.py"


def _write(base: Path, files: dict[str, str]) -> None:
    for rel, text in files.items():
        path = base / rel
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")


class HwmonTests(unittest.TestCase):
    def test_fake_tree(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write(root, {
                "hwmon0/name": "k10temp\n", "hwmon0/temp1_input": "45500\n", "hwmon0/temp1_label": "Tctl\n",
                "hwmon1/name": "nct6775\n", "hwmon1/fan1_input": "1200\n", "hwmon1/pwm1": "128\n",
                "hwmon1/in0_input": "1104\n", "hwmon1/temp2_input": "garbage\n",
                "hwmon2/name": "nvme\n", "hwmon2/temp1_input": "40000\n",
            })
            with mock.patch.object(hwsensors, "_HWMON", root):
                hw = hwsensors.HardwareMonitor()
                hw.refresh()
                sensors = hw._sensors  # noqa: SLF001
        by_chip = {(s["chip"], s["type"]): s for s in sensors}
        self.assertNotIn("nvme", {s["chip"] for s in sensors}, "nvme is read by the storage tab")
        tctl = by_chip[("k10temp", "Temperature")]
        self.assertEqual((tctl["value"], tctl["name"], tctl["group"]), (45.5, "Tctl", "cpu"))
        fan = by_chip[("nct6775", "Fan")]
        self.assertEqual((fan["value"], fan["pct"], fan["group"]), (1200.0, 50, "board"))
        self.assertAlmostEqual(by_chip[("nct6775", "Voltage")]["value"], 1.104)
        self.assertFalse(any(s["chip"] == "nct6775" and s["type"] == "Temperature" for s in sensors))

    def test_duplicate_labels_are_told_apart(self) -> None:
        """nct6687 on MSI boards labels temp3 and temp7 both "Thermistor 15"."""
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write(root, {
                "hwmon4/name": "nct6687\n",
                "hwmon4/temp3_input": "96500\n", "hwmon4/temp3_label": "Thermistor 15\n",
                "hwmon4/temp5_input": "42000\n", "hwmon4/temp5_label": "Thermistor 16\n",
                "hwmon4/temp7_input": "70000\n", "hwmon4/temp7_label": "Thermistor 15\n",
            })
            with mock.patch.object(hwsensors, "_HWMON", root):
                hw = hwsensors.HardwareMonitor()
                hw.refresh()
                names = {s["name"]: s["value"] for s in hw._sensors}  # noqa: SLF001
        self.assertEqual(names, {"Thermistor 15 (temp3)": 96.5, "Thermistor 16": 42.0, "Thermistor 15 (temp7)": 70.0})

    def test_missing_hwmon(self) -> None:
        with mock.patch.object(hwsensors, "_HWMON", Path("/nonexistent/hwmon")):
            hw = hwsensors.HardwareMonitor()
            hw.refresh()
            self.assertEqual(hw._sensors, [])  # noqa: SLF001


class BatteryTests(unittest.TestCase):
    def test_discharging_energy(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write(root, {
                "hidpp_battery_0/type": "Battery", "hidpp_battery_0/scope": "Device",  # a mouse: ignored
                "BAT0/type": "Battery", "BAT0/status": "Discharging", "BAT0/capacity": "50",
                "BAT0/energy_now": "25000000", "BAT0/energy_full": "50000000", "BAT0/energy_full_design": "60000000",
                "BAT0/power_now": "10000000", "BAT0/voltage_now": "12000000", "BAT0/technology": "Li-ion",
                "AC/type": "Mains", "AC/online": "0",
            })
            with mock.patch.object(battery, "_ROOT", root):
                b = battery.sample()
        assert b is not None
        self.assertEqual(b["state"], "discharging")
        self.assertEqual((b["percent"], b["capacity_mwh"], b["full_mwh"], b["health"]), (50, 25000, 50000, 83))
        self.assertEqual(b["rate_mw"], -10000)
        self.assertEqual(b["remaining_s"], 9000)
        self.assertEqual(b["chemistry"], "Li-Ion")

    def test_charge_units_and_ac(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _write(root, {
                "BAT1/type": "Battery", "BAT1/status": "Full", "BAT1/charge_now": "4000000",
                "BAT1/charge_full": "4000000", "BAT1/voltage_min_design": "11100000",
                "ADP1/type": "Mains", "ADP1/online": "1",
            })
            with mock.patch.object(battery, "_ROOT", root):
                b = battery.sample()
        assert b is not None
        self.assertEqual((b["state"], b["full_mwh"], b["percent"]), ("ac", 44400, 100))

    def test_desktop_without_battery(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(battery, "_ROOT", Path(tmp)):
            self.assertIsNone(battery.sample())


class ProcParseTests(unittest.TestCase):
    def test_loadavg(self) -> None:
        self.assertEqual(parse.parse_loadavg("0.52 0.40 0.30 3/1234 5678\n"), {"load1": 0.52, "running": 3, "tasks": 1234})
        self.assertEqual(parse.parse_loadavg("")["load1"], None)

    def test_net_dev(self) -> None:
        text = (
            "Inter-|   Receive                                                |  Transmit\n"
            " face |bytes    packets errs drop fifo frame compressed multicast|bytes    packets\n"
            "    lo: 100 1 0 0 0 0 0 0 200 2 0 0 0 0 0 0\n"
            "enp5s0: 123456 10 0 0 0 0 0 0 654321 20 0 0 0 0 0 0\n"
        )
        self.assertEqual(parse.parse_net_dev(text)["enp5s0"], {"rx": 123456, "tx": 654321})

    def test_pid_stat_with_tricky_comm(self) -> None:
        fields = " ".join(["S", "1"] + ["0"] * 9 + ["7", "3"] + ["0"] * 4 + ["5", "0", "99", "0", "42"])
        st = parse.parse_pid_stat(f"1234 (a) b (c)) {fields}")
        assert st is not None
        self.assertEqual((st["comm"], st["ticks"], st["threads"], st["starttime"]), ("a) b (c)", 10, 5, 99))
        self.assertIsNone(parse.parse_pid_stat("1234 (truncated"))

    def test_os_release(self) -> None:
        data = parse.parse_os_release('# c\nNAME="CachyOS Linux"\nID=cachyos\n\n')
        self.assertEqual(data, {"NAME": "CachyOS Linux", "ID": "cachyos"})

    def test_real_proc_files(self) -> None:
        """Read-only pass over this machine's /proc: the parsers must accept the live kernel format."""
        stat = parse.parse_proc_stat(Path("/proc/stat").read_text())
        self.assertTrue(stat)
        mem = parse.parse_meminfo(Path("/proc/meminfo").read_text())
        self.assertGreater(mem.get("MemTotal", 0), 0)
        self.assertIn("lo", parse.parse_net_dev(Path("/proc/net/dev").read_text()))
        self.assertIsNotNone(parse.parse_pid_stat(Path("/proc/self/stat").read_text()))


def _diag_body(family: int, state: int, src: str, sport: int, dst: str, dport: int, uid: int, inode: int,
               tx: int | None = None, rx: int | None = None) -> bytes:
    def raw(ip: str) -> bytes:
        packed = socket.inet_pton(family, ip)
        return packed + bytes(16 - len(packed))

    body = struct.pack("=BBBB", family, state, 0, 0)
    body += struct.pack("!HH16s16s", sport, dport, raw(src), raw(dst))
    body += struct.pack("=I8sIIIII", 0, bytes(8), 0, 0, 0, uid, inode)
    if tx is not None:
        info = bytearray(netlink._TCPI_BYTES_ACKED + 16)  # noqa: SLF001
        struct.pack_into("=QQ", info, netlink._TCPI_BYTES_ACKED, tx, rx)  # noqa: SLF001
        attr = struct.pack("=HH", 4 + len(info), netlink._INET_DIAG_INFO) + bytes(info)  # noqa: SLF001
        body += attr + bytes((-len(attr)) % 4)
    return body


class NetlinkTests(unittest.TestCase):
    def test_parse_synthetic_tcp(self) -> None:
        v4 = _diag_body(socket.AF_INET, 1, "192.168.1.10", 50000, "93.184.216.34", 443, 1000, 77, tx=1500, rx=9000)
        v6 = _diag_body(socket.AF_INET6, 6, "::ffff:10.0.0.2", 40000, "::ffff:1.1.1.1", 853, 0, 78)

        def fake_dump(_proto, _type, payload):
            return iter([v4] if payload[0] == socket.AF_INET else [v6])

        with mock.patch.object(netlink, "_dump", fake_dump):
            rows = netlink.sockets(socket.IPPROTO_TCP)
        a, b = rows
        self.assertEqual((a["state"], a["local_ip"], a["remote_ip"], a["remote_port"]), ("ESTABLISHED", "192.168.1.10", "93.184.216.34", 443))
        self.assertEqual((a["tx"], a["rx"], a["uid"], a["inode"]), (1500, 9000, 1000, 77))
        self.assertEqual((b["state"], b["remote_ip"], b["rx"]), ("TIME_WAIT", "1.1.1.1", 0), "IPv4-mapped IPv6 shown as IPv4")

    def test_attrs_stop_on_bad_length(self) -> None:
        self.assertEqual(list(netlink._attrs(struct.pack("=HH", 2, 1) + b"xxxx", 0)), [])  # noqa: SLF001

    def test_real_listen_socket(self) -> None:
        """Unprivileged sock_diag on this machine: our own listening socket must be listed."""
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as srv:
            srv.bind(("127.0.0.1", 0))
            srv.listen()
            port = srv.getsockname()[1]
            rows = netlink.sockets(socket.IPPROTO_TCP)
        mine = [r for r in rows if r["local_port"] == port and r["local_ip"] == "127.0.0.1"]
        self.assertEqual(len(mine), 1)
        self.assertEqual(mine[0]["state"], "LISTEN")

    def test_real_addresses(self) -> None:
        self.assertTrue(any("127.0.0.1" in a["ipv4"] for a in netlink.addresses().values()))


class ConnectionMonitorTests(unittest.TestCase):
    def test_filtering_rates_and_blacklist(self) -> None:
        def row(state, rip, rport, rx, tx, lport=50000):
            return {"state": state, "local_ip": "192.168.1.10", "local_port": lport, "remote_ip": rip,
                    "remote_port": rport, "uid": 1000, "inode": 0, "rx": rx, "tx": tx}

        tcp_rows = [
            [row("ESTABLISHED", "8.8.8.8", 443, 1000, 100), row("LISTEN", "0.0.0.0", 0, 0, 0, 22),
             row("ESTABLISHED", "127.0.0.1", 8080, 0, 0), row("ESTABLISHED", "192.168.1.1", 53, 0, 0, 40000)],
            [row("ESTABLISHED", "8.8.8.8", 443, 3000, 100), row("ESTABLISHED", "192.168.1.1", 53, 0, 0, 40000)],
        ]
        calls = iter(tcp_rows)

        def fake_sockets(proto):
            return next(calls) if proto == socket.IPPROTO_TCP else []

        with tempfile.TemporaryDirectory() as tmp:
            mon = connmon.ConnectionMonitor(geo_dir(), Path(tmp) / "bl.txt")
            mon.blacklist.import_text("8.8.8.0/24\n")
            with mock.patch.object(netlink, "sockets", fake_sockets), mock.patch("time.monotonic", side_effect=[100.0, 102.0]):
                mon.stats(resolve=False)
                res = mon.stats(resolve=False)
        conns = {c["remote"]: c for c in res["connections"]}
        self.assertEqual(set(conns), {"8.8.8.8", "192.168.1.1"}, "loopback and LISTEN are hidden")
        google = conns["8.8.8.8"]
        self.assertEqual(google["rx_bps"], 1000.0)
        self.assertTrue(google["flagged"])
        self.assertEqual(google["service"], "HTTPS")
        self.assertFalse(google["closable"])
        self.assertEqual(conns["192.168.1.1"]["asn"], "Réseau local")
        self.assertEqual(res["summary"]["flagged"], 1)
        if res["geo"]:
            self.assertEqual(google["country"], "US")


class AgentRobustnessTests(unittest.TestCase):
    def test_hostile_lines_do_not_kill_the_agent(self) -> None:
        lines = ["[1]", "42", '"text"', '{"id": 5}', '{"id": 6, "method": ["get_version"]}',
                 '{"id": 7, "method": "kill_process", "args": ["x", "y"]}', '{"id": 8, "method": "get_version"}']
        out = subprocess.run([sys.executable, "-I", str(_AGENT)], input="\n".join(lines) + "\n",
                             capture_output=True, text=True, timeout=60, check=True,
                             env={"PYTHONPATH": "", "DASHBOARD_USER_DIR": tempfile.gettempdir()})
        replies = [json.loads(line) for line in out.stdout.splitlines()]  # stdout carries JSON only
        by_id = {r.get("id"): r for r in replies}
        self.assertTrue(by_id[8]["result"]["ok"])
        self.assertFalse(by_id[6]["result"]["ok"])
        self.assertFalse(by_id[7]["result"]["ok"])
        self.assertNotIn(5, by_id)


class BridgeContractTests(unittest.TestCase):
    """shell.py needs WebKitGTK; read its tables with ast so the contract is checked on any machine."""

    @classmethod
    def setUpClass(cls) -> None:
        tree = ast.parse((_ROOT / "src" / "dashboard" / "shell.py").read_text(encoding="utf-8"))
        cls.local = set()
        cls.handlers = set()
        for node in ast.walk(tree):
            if isinstance(node, ast.Assign) and any(getattr(t, "id", "") == "_LOCAL_METHODS" for t in node.targets):
                cls.local = {elt.value for elt in node.value.elts}
            if isinstance(node, ast.FunctionDef) and node.name.startswith("_local_"):
                cls.handlers.add(node.name[len("_local_"):])

    def test_every_local_method_has_a_handler(self) -> None:
        self.assertTrue(self.local)
        self.assertEqual(self.local - self.handlers, set())

    def test_ui_calls_are_exposed(self) -> None:
        exposed = self.local | (Api.METHODS - {"import_blacklist_text", "diagnostic_report"})
        called: set[str] = set()
        for js in (_ROOT / "ui").glob("*.js"):
            text = js.read_text(encoding="utf-8")
            called |= set(re.findall(r"\b(?:a|api\(\)|bridge)\.([a-z][a-z0-9_]+)\(", text))
            called |= set(re.findall(r'\bcall(?:Sync)?\("([a-z_]+)"', text))
            # Windows-only calls the UI probes first (typeof a.x !== "function") are optional.
            called -= set(re.findall(r'typeof (?:a|api\(\)|bridge)\.([a-z_]+) !== "function"', text))
        self.assertTrue(called)
        self.assertEqual(called - exposed, set())

    def test_shell_only_agent_methods_stay_hidden(self) -> None:
        """The page saves a diagnostic through the shell's dialog, never by asking the agent for the raw report."""
        text = (_ROOT / "src" / "dashboard" / "shell.py").read_text(encoding="utf-8")
        m = re.search(r"^_AGENT_METHODS = tuple\(sorted\(Api\.METHODS - \{([^}]*)\}\)\)", text, re.M)
        self.assertIsNotNone(m)
        self.assertEqual(set(re.findall(r'"([a-z_]+)"', m.group(1))), {"import_blacklist_text", "diagnostic_report"})

    def test_agent_methods_exist(self) -> None:
        self.assertEqual({m for m in Api.METHODS if not callable(getattr(Api, m, None))}, set())


class GpuSourceTests(unittest.TestCase):
    def test_every_card_names_its_linux_source(self) -> None:
        """The UI shows "LibreHardwareMonitor" when `source` is missing: every card must carry nvml or drm."""
        res = Api().sys_stats("gpu")
        self.assertTrue(res["ok"], res.get("error"))
        for card in res["gpu"]["gpus"]:
            self.assertIn(card.get("source"), {"nvml", "drm"}, card.get("name"))


class LegalDocTests(unittest.TestCase):
    def test_traversal_rejected(self) -> None:
        for name, lang in (("../../VERSION", "fr"), ("terms", "../fr"), ("terms/../privacy", "fr")):
            self.assertFalse(about_info.legal_document(name, lang)["ok"])
        for doc in ("terms", "privacy", "mentions", "notices"):
            for lang in ("fr", "en"):
                self.assertTrue(about_info.legal_document(doc, lang)["ok"], (doc, lang))


if __name__ == "__main__":
    unittest.main()


class LicenseConsistencyTests(unittest.TestCase):
    """One license everywhere: GPL-3.0-or-later (PolyForm only for the releases made before the switch)."""

    def test_single_license(self) -> None:
        self.assertIn("GNU GENERAL PUBLIC LICENSE", (_ROOT / "LICENSE").read_text(encoding="utf-8")[:200])
        meta = (_ROOT / "data" / "io.github.mraurevox.Dashboard.metainfo.xml").read_text(encoding="utf-8")
        self.assertIn("<project_license>GPL-3.0-or-later</project_license>", meta)
        sources = [*(_ROOT / "src").rglob("*.py"), *(_ROOT / "tests").glob("*.py"), *(_ROOT / "ui").glob("*.js"),
                   *(_ROOT / "ui").glob("*.css"), _ROOT / "ui" / "index.html"]
        for path in sources:
            head = path.read_text(encoding="utf-8")[:400]
            self.assertIn("GPL-3.0-or-later", head, path.name)
            self.assertNotIn("All rights reserved", head, path.name)
        for path in [*(_ROOT / "ui" / "legal").glob("*.md"), *_ROOT.glob("*.md"), _ROOT / "NOTICE"]:
            text = path.read_text(encoding="utf-8")
            if "PolyForm" in text:
                self.assertRegex(text, r"0\.7\.0", f"{path.name} names PolyForm outside the pre-switch releases")

    def test_flatpak_ships_license_texts(self) -> None:
        manifest = (_ROOT / "io.github.mraurevox.Dashboard.yml").read_text(encoding="utf-8")
        self.assertIn("/app/share/licenses/io.github.mraurevox.Dashboard LICENSE NOTICE", manifest)
        self.assertTrue((_ROOT / "ui" / "fonts" / "OFL.txt").is_file())

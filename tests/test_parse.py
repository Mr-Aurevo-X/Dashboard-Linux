# Copyright (c) 2026 Mr-Aurevo-X. All rights reserved.
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

import unittest

from dashboard.parse import (
    parent_disk,
    parse_diskstats,
    parse_ip_port,
    parse_meminfo,
    parse_mountinfo,
    parse_pid_stat,
    parse_proc_net,
    parse_proc_stat,
    parse_swaps,
    percents,
    usable_mount,
)
from dashboard.services import service_for


class ProcTests(unittest.TestCase):
    def test_percents(self) -> None:
        usage, kernel = percents((100, 40, 10), (200, 90, 30))
        self.assertAlmostEqual(usage or 0, 50.0)
        self.assertAlmostEqual(kernel or 0, 20.0)

    def test_proc_stat(self) -> None:
        parsed = parse_proc_stat("cpu  10 0 5 20 5 1 1 0\ncpu0 10 0 5 20 5 1 1 0\nintr 9 1\nctxt 8\n")
        self.assertIsNotNone(parsed["total"])
        self.assertEqual(len(parsed["cpus"]), 1)
        self.assertEqual(parsed["intr"], 9)
        self.assertEqual(parsed["ctxt"], 8)

    def test_pid_stat(self) -> None:
        text = "1 (sys tem) S 7 1 1 0 -1 4194560 1 2 3 4 10 20 0 0 20 0 5 0 100 200 30 extra\n"
        parsed = parse_pid_stat(text)
        assert parsed is not None
        self.assertEqual(parsed["comm"], "sys tem")
        self.assertEqual(parsed["state"], "S")
        self.assertEqual(parsed["ppid"], 7)
        self.assertEqual(parsed["ticks"], 30)
        self.assertEqual(parsed["threads"], 5)
        self.assertEqual(parsed["starttime"], 100)

    def test_meminfo(self) -> None:
        info = parse_meminfo("MemTotal: 1024 kB\nMemFree: 2 kB\n")
        self.assertEqual(info["MemTotal"], 1024 * 1024)
        self.assertEqual(info["MemFree"], 2048)

    def test_swaps(self) -> None:
        text = "Filename Type Size Used Priority\n/dev/zram0 partition 1024 512 100\n"
        self.assertEqual(parse_swaps(text)[0], {"path": "/dev/zram0", "kind": "partition", "total": 1024 * 1024, "used": 512 * 1024})


class DiskNetTests(unittest.TestCase):
    def test_diskstats(self) -> None:
        text = " 259 0 nvme0n1 1 2 10 0 3 4 20 0 0 0 0 0 0 0 0\n"
        self.assertEqual(parse_diskstats(text)["nvme0n1"], {"rsect": 10, "wsect": 20})

    def test_parent_disk(self) -> None:
        self.assertEqual(parent_disk("nvme0n1p2"), "nvme0n1")
        self.assertEqual(parent_disk("sda1"), "sda")
        self.assertEqual(parent_disk("mmcblk0p1"), "mmcblk0")
        self.assertEqual(parent_disk("nvme0n1"), "nvme0n1")

    def test_mounts(self) -> None:
        text = (
            "36 35 98:0 / /home rw - ext4 /dev/nvme0n1p2 rw\n"
            "20 1 0:21 / /sys rw - sysfs sysfs rw\n"
            "40 1 8:65 / /run/media/me/Backup rw - ntfs3 /dev/sde1 rw\n"
            "41 1 0:50 / /run/user/1000/doc rw - fuse.xdg-document-portal portal rw\n"
        )
        rows = parse_mountinfo(text)
        self.assertEqual(rows[0]["mountpoint"], "/home")
        self.assertEqual([usable_mount(r) for r in rows], [True, False, True, False])

    def test_unescape(self) -> None:
        text = "1 2 3 4 /home/My\\040Docs rw - ext4 /dev/sda1 rw\n"
        self.assertEqual(parse_mountinfo(text)[0]["mountpoint"], "/home/My Docs")

    def test_ip_port(self) -> None:
        self.assertEqual(parse_ip_port("0100007F:0050", False), ("127.0.0.1", 80))
        ip, port = parse_ip_port("00000000000000000000000001000000:0000", True)
        self.assertEqual(port, 0)
        self.assertEqual(ip, "::1")

    def test_tcp_line(self) -> None:
        text = "sl local rem st tx uid timeout inode\n0: 0100007F:0050 0100007F:1F90 01 00000000:00000000 00:00000000 00000000 1000 0 42 1 0 0 0\n"
        rows = parse_proc_net(text, "tcp", False)
        self.assertEqual(rows[0]["local_port"], 80)
        self.assertEqual(rows[0]["uid"], 1000)


class ServiceTests(unittest.TestCase):
    def test_services(self) -> None:
        self.assertEqual(service_for("tcp", 443), "HTTPS")
        self.assertEqual(service_for("udp", 443), "QUIC")
        self.assertEqual(service_for("tcp", 22), "SSH")


if __name__ == "__main__":
    unittest.main()

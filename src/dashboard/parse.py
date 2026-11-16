# Copyright (c) 2026 Mr-Aurevo-X. All rights reserved.
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

"""Pure parsers for /proc and /sys text. Safe to unit-test on any OS."""
from __future__ import annotations

import re
import socket

_SKIP_FS = {
    "proc", "sysfs", "devtmpfs", "devpts", "tmpfs", "cgroup", "cgroup2", "pstore",
    "securityfs", "debugfs", "tracefs", "fusectl", "configfs", "binfmt_misc",
    "autofs", "mqueue", "hugetlbfs", "efivarfs", "bpf", "nsfs", "ramfs", "overlay",
    "squashfs", "erofs", "rpc_pipefs", "nfsd", "fuse.portal",
    "fuse.gvfsd-fuse", "fuse.kio-fuse", "fuse.xdg-document-portal",
}
_SKIP_PREFIXES = ("/proc", "/sys", "/dev", "/run", "/newroot", "/var/lib/flatpak")


def percents(prev: tuple[int, int, int], cur: tuple[int, int, int]) -> tuple[float | None, float | None]:
    """(total, idle, kernel) counters → usage % and kernel %."""
    delta = cur[0] - prev[0]
    if delta <= 0:
        return None, None
    usage = (delta - (cur[1] - prev[1])) / delta * 100
    kernel = (cur[2] - prev[2]) / delta * 100
    return max(0.0, min(100.0, usage)), max(0.0, min(100.0, kernel))


def _cpu_fields(parts: list[str]) -> tuple[int, int, int] | None:
    try:
        nums = [int(item) for item in parts]
    except ValueError:
        return None
    if len(nums) < 4:
        return None
    idle = nums[3] + (nums[4] if len(nums) > 4 else 0)
    total = sum(nums[:8]) if len(nums) >= 8 else sum(nums)
    system = nums[2]
    irq = nums[5] if len(nums) > 5 else 0
    soft = nums[6] if len(nums) > 6 else 0
    return total, idle, system + irq + soft


def parse_proc_stat(text: str) -> dict:
    cpus: list[tuple[int, int, int]] = []
    total: tuple[int, int, int] | None = None
    intr = ctxt = created = None
    for line in text.splitlines():
        if line.startswith("cpu"):
            name, _, rest = line.partition(" ")
            fields = _cpu_fields(rest.split())
            if fields is None:
                continue
            if name == "cpu":
                total = fields
            elif name.startswith("cpu") and name[3:].isdigit():
                cpus.append(fields)
        elif line.startswith("intr "):
            intr = _first_int(line)
        elif line.startswith("ctxt "):
            ctxt = _first_int(line)
        elif line.startswith("processes "):
            created = _first_int(line)
    return {"total": total, "cpus": cpus, "intr": intr, "ctxt": ctxt, "created": created}


def _first_int(line: str) -> int | None:
    parts = line.split()
    if len(parts) < 2:
        return None
    try:
        return int(parts[1])
    except ValueError:
        return None


def parse_meminfo(text: str) -> dict[str, int]:
    out: dict[str, int] = {}
    for line in text.splitlines():
        key, _, rest = line.partition(":")
        bits = rest.strip().split()
        if not bits:
            continue
        try:
            value = int(bits[0])
        except ValueError:
            continue
        if len(bits) > 1 and bits[1] == "kB":
            value *= 1024
        out[key] = value
    return out


def parse_loadavg(text: str) -> dict:
    parts = text.split()
    if len(parts) < 4:
        return {"load1": None, "running": None, "tasks": None}
    running, _, tasks = parts[3].partition("/")
    try:
        return {"load1": float(parts[0]), "running": int(running), "tasks": int(tasks)}
    except ValueError:
        return {"load1": None, "running": None, "tasks": None}


def parse_pid_stat(text: str) -> dict | None:
    end = text.rfind(")")
    start = text.find("(")
    if start < 0 or end < start or end + 2 >= len(text):
        return None
    parts = text[end + 2 :].split()
    if len(parts) < 22:
        return None
    try:
        ppid = int(parts[1])
        utime = int(parts[11])
        stime = int(parts[12])
        threads = int(parts[17])
        starttime = int(parts[19])
        rss = int(parts[21])
    except ValueError:
        return None
    return {
        "comm": text[start + 1 : end], "state": parts[0], "ppid": ppid, "ticks": utime + stime,
        "threads": threads, "starttime": starttime, "rss_pages": rss,
    }


def parse_net_dev(text: str) -> dict[str, dict[str, int]]:
    out: dict[str, dict[str, int]] = {}
    for line in text.splitlines():
        if ":" not in line:
            continue
        name, _, rest = line.partition(":")
        try:
            nums = [int(item) for item in rest.split()]
        except ValueError:
            continue
        if len(nums) < 9:
            continue
        out[name.strip()] = {"rx": nums[0], "tx": nums[8]}
    return out


def parse_diskstats(text: str) -> dict[str, dict[str, int]]:
    out: dict[str, dict[str, int]] = {}
    for line in text.splitlines():
        parts = line.split()
        if len(parts) < 14:
            continue
        try:
            out[parts[2]] = {"rsect": int(parts[5]), "wsect": int(parts[9])}
        except ValueError:
            continue
    return out


def unescape_mount(value: str) -> str:
    out: list[str] = []
    index = 0
    while index < len(value):
        if value[index] == "\\" and index + 4 <= len(value) and value[index + 1 : index + 4].isdigit():
            out.append(chr(int(value[index + 1 : index + 4], 8)))
            index += 4
        else:
            out.append(value[index])
            index += 1
    return "".join(out)


def parse_mountinfo(text: str) -> list[dict]:
    rows: list[dict] = []
    for line in text.splitlines():
        left, sep, right = line.partition(" - ")
        if not sep:
            continue
        left_parts = left.split()
        right_parts = right.split()
        if len(left_parts) < 5 or len(right_parts) < 2:
            continue
        rows.append({
            "mountpoint": unescape_mount(left_parts[4]),
            "fstype": right_parts[0],
            "source": unescape_mount(right_parts[1]),
        })
    return rows


def usable_mount(row: dict) -> bool:
    fstype = row.get("fstype", "")
    mount = row.get("mountpoint", "")
    if fstype in _SKIP_FS or not mount.startswith("/"):
        return False
    if mount.startswith("/run/media/"):
        return True
    if mount != "/" and any(mount == prefix or mount.startswith(prefix + "/") for prefix in _SKIP_PREFIXES):
        return False
    if mount == "/app" or mount.startswith("/app/"):
        return False
    if fstype in {"autofs"}:
        return False
    return True


def parent_disk(name: str) -> str:
    if re.fullmatch(r"nvme\d+n\d+p\d+", name):
        return name.rsplit("p", 1)[0]
    if re.fullmatch(r"(?:mmcblk|loop|nbd)\d+p\d+", name):
        return re.sub(r"p\d+$", "", name)
    matched = re.fullmatch(r"((?:sd|vd|xvd|hd)[a-z])\d+", name)
    if matched:
        return matched.group(1)
    return name


def dev_name(source: str) -> str:
    if source.startswith("/dev/"):
        return source.rsplit("/", 1)[-1]
    return source


def parse_ip_port(token: str, ipv6: bool) -> tuple[str, int]:
    ip_hex, _, port_hex = token.partition(":")
    port = int(port_hex, 16) if port_hex else 0
    if not ipv6:
        ip = socket.inet_ntoa(int(ip_hex, 16).to_bytes(4, "little"))
        return ip, port
    raw = bytes.fromhex(ip_hex)
    groups = [raw[index : index + 4][::-1] for index in range(0, 16, 4)]
    return socket.inet_ntop(socket.AF_INET6, b"".join(groups)), port


_TCP_STATES = {
    "01": "Établi",
    "02": "SYN envoyé",
    "03": "SYN reçu",
    "04": "FIN-WAIT-1",
    "05": "FIN-WAIT-2",
    "06": "TIME-WAIT",
    "07": "Fermé",
    "08": "CLOSE-WAIT",
    "09": "LAST-ACK",
    "0A": "Écoute",
    "0B": "CLOSING",
}


def parse_proc_net(text: str, proto: str, ipv6: bool) -> list[dict]:
    rows: list[dict] = []
    for line in text.splitlines()[1:]:
        parts = line.split()
        if len(parts) < 10:
            continue
        try:
            local_ip, local_port = parse_ip_port(parts[1], ipv6)
            remote_ip, remote_port = parse_ip_port(parts[2], ipv6)
            uid = int(parts[7])
        except (ValueError, OSError):
            continue
        state = _TCP_STATES.get(parts[3].upper(), parts[3]) if proto == "tcp" else "UDP"
        rows.append({
            "proto": proto,
            "local_ip": local_ip,
            "local_port": local_port,
            "remote_ip": remote_ip,
            "remote_port": remote_port,
            "state": state,
            "uid": uid,
            "inode": parts[9],
        })
    return rows


def parse_swaps(text: str) -> list[dict]:
    rows: list[dict] = []
    for line in text.splitlines()[1:]:
        parts = line.split()
        if len(parts) < 4:
            continue
        try:
            total = int(parts[2]) * 1024
            used = int(parts[3]) * 1024
        except ValueError:
            continue
        rows.append({"path": parts[0], "kind": parts[1], "total": total, "used": used})
    return rows


def parse_os_release(text: str) -> dict[str, str]:
    data: dict[str, str] = {}
    for line in text.splitlines():
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        data[key] = value.strip().strip('"')
    return data

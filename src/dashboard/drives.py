# Copyright (c) 2026 Mr-Aurevo-X. All rights reserved.
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

"""Mounted volumes (mountinfo + statvfs), backing disk identity (sysfs), temperature (hwmon / UDisks2),
SMART health (UDisks2 over D-Bus, readable without root) and live read / write rates (/proc/diskstats).

A volume is keyed by its mount point (the Windows build uses the drive letter). Several mounts of the
same filesystem (btrfs subvolumes, bind mounts) collapse into one card.
"""
from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path

from dashboard.parse import parse_diskstats, parse_mountinfo, usable_mount
from dashboard.readutil import read_int, read_text

_NETWORK_FS = {"nfs", "nfs4", "cifs", "smb3", "smbfs", "fuse.sshfs", "9p", "virtiofs", "davfs"}
_HIDDEN_PREFIXES = ("/boot", "/efi", "/snap", "/var/lib/docker", "/var/lib/containers")
_KELVIN = 273.15
_SMART_KNOWN = frozenset({1, 3, 4, 5, 7, 9, 12, 177, 190, 194, 197, 198, 199, 202, 231, 233, 241, 246})
_LIFE_ATTRS = (231, 233, 177, 202)
_HEALTH_TTL_S = 60.0
_UNIT_MS, _UNIT_MK = 2, 4
_UD = "org.freedesktop.UDisks2"


def _block_name(source: str) -> str:
    """/dev/mapper/x and /dev/disk/by-* symlinks → kernel name (dm-0, nvme0n1p2…)."""
    if not source.startswith("/dev/"):
        return ""
    return os.path.basename(os.path.realpath(source))


def _disk_of(name: str) -> str:
    """Partition / device-mapper node → whole disk (follows LUKS and LVM slaves)."""
    seen = 0
    while name and seen < 8:
        seen += 1
        slaves = Path(f"/sys/class/block/{name}/slaves")
        if slaves.is_dir():
            inner = sorted(p.name for p in slaves.iterdir())
            if inner:
                name = inner[0]
                continue
        if Path(f"/sys/class/block/{name}/partition").exists():
            parent = os.path.basename(os.path.dirname(os.path.realpath(f"/sys/class/block/{name}")))
            name = parent
            continue
        return name
    return name


def _bus(disk: str) -> str:
    if disk.startswith("nvme"):
        return "NVMe"
    if disk.startswith("mmcblk"):
        return "SD"
    if disk.startswith(("vd", "xvd")):
        return "VirtIO"
    if disk.startswith("sr"):
        return "SATA"
    path = os.path.realpath(f"/sys/block/{disk}")
    if "/usb" in path:
        return "USB"
    if "/ata" in path:
        return "SATA"
    return "SCSI" if disk.startswith("sd") else ""


def _model(disk: str) -> str:
    text = read_text(f"/sys/block/{disk}/device/model") or ""
    if not text.strip():
        for line in (read_text(f"/sys/block/{disk}/device/uevent") or "").splitlines():
            if line.startswith("MODEL="):
                text = line[6:]
    return " ".join(text.split())


def _by_link(kind: str) -> dict[str, str]:
    """kernel name → label / uuid from /dev/disk/by-label or by-uuid."""
    out: dict[str, str] = {}
    root = Path(f"/dev/disk/by-{kind}")
    try:
        for link in root.iterdir():
            text = re.sub(r"\\x([0-9a-fA-F]{2})", lambda m: chr(int(m.group(1), 16)), link.name)
            out[os.path.basename(os.path.realpath(link))] = text
    except OSError:
        pass
    return out


def _kind(fstype: str, disk: str, bus: str) -> str:
    if fstype in _NETWORK_FS:
        return "network"
    if disk.startswith("sr"):
        return "optical"
    if bus in ("USB", "SD") or (read_text(f"/sys/block/{disk}/removable") or "").strip() == "1":
        return "removable"
    return "fixed"


def _mounts() -> list[dict]:
    """Host mount table: /proc/1/mountinfo sees the real namespace; ours is the fallback."""
    for path in ("/proc/1/mountinfo", "/proc/self/mountinfo"):
        text = read_text(path)
        if text:
            return parse_mountinfo(text)
    return []


# ------------------------------------------------------------------ UDisks2 (SMART, rotation rate)


def _busctl(*args: str) -> dict | list | None:
    exe = shutil.which("busctl")
    if exe is None:
        return None
    try:
        res = subprocess.run([exe, "--system", "--json=short", *args], capture_output=True, text=True, timeout=4, check=False)
    except (OSError, subprocess.SubprocessError):
        return None
    if res.returncode != 0:
        return None
    try:
        return json.loads(res.stdout)
    except ValueError:
        return None


def _plausible(value: int | None, limit: int) -> int | None:
    return value if value is not None and 0 < value <= limit else None


def _ata_health(attrs: list) -> dict | None:
    """attrs: UDisks2 (id, name, flags, value, worst, threshold, pretty, pretty_unit, expansion)."""
    table = {int(a[0]): (int(a[3]), int(a[6]), int(a[7])) for a in attrs}
    if len(table.keys() & _SMART_KNOWN) < 3:
        return None
    pretty = {i: v[1] for i, v in table.items()}
    life_vals = [table[i][0] for i in _LIFE_ATTRS if i in table and 0 < table[i][0] <= 100]
    life = min(life_vals) if life_vals else None
    hours = None
    if 9 in table:
        hours = pretty[9] // 3_600_000 if table[9][2] == _UNIT_MS else pretty[9]
    written = next((_plausible(pretty[i] * 512, 200 * 1024**5) for i in (241, 246) if pretty.get(i)), None)
    reallocated, pending, uncorrectable = pretty.get(5), pretty.get(197), pretty.get(198)
    level = "good"
    if (uncorrectable or 0) > 0 or (life is not None and life <= 10):
        level = "crit"
    elif (reallocated or 0) > 0 or (pending or 0) > 0 or (life is not None and life <= 20):
        level = "warn"
    return {
        "level": level, "life": life, "hours": _plausible(hours, 300_000), "written": written,
        "reallocated": reallocated, "pending": pending, "power_cycles": _plausible(pretty.get(12), 1_000_000),
    }


def _nvme_health(attrs: dict, props: dict) -> dict:
    used = int(attrs.get("percent_used", 0))
    warning = bool(props.get("SmartCriticalWarning"))
    return {
        "level": "crit" if warning or used >= 100 else "warn" if used >= 80 else "good",
        "life": max(0, 100 - min(used, 100)),
        "hours": _plausible(props.get("SmartPowerOnHours"), 300_000),
        "written": _plausible(attrs.get("total_data_written"), 200 * 1024**5),
        "reallocated": None,
        "pending": attrs.get("media_errors") or None,
        "power_cycles": _plausible(attrs.get("power_cycles"), 1_000_000),
        "spare": attrs.get("avail_spare"),
    }


def _unwrap(variant_map: dict) -> dict:
    return {k: v.get("data") if isinstance(v, dict) else v for k, v in variant_map.items()}


class _UDisks:
    """Per-disk (kernel name) SMART health, temperature and rotation rate, refreshed once a minute."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._at = 0.0
        self._data: dict[str, dict] = {}

    def get(self, disk: str) -> dict:
        with self._lock:
            if time.monotonic() - self._at > _HEALTH_TTL_S:
                self._at = time.monotonic()
                self._data = self._query()
            return self._data.get(disk, {})

    def _query(self) -> dict[str, dict]:
        res = _busctl("call", _UD, "/org/freedesktop/UDisks2", "org.freedesktop.DBus.ObjectManager", "GetManagedObjects")
        if not isinstance(res, dict) or not res.get("data"):
            return {}
        objects = res["data"][0]
        by_drive: dict[str, dict] = {}
        for ifaces in objects.values():
            block = ifaces.get(f"{_UD}.Block")
            if not block or ifaces.get(f"{_UD}.Partition"):
                continue
            props = _unwrap(block)
            device = bytes(props.get("Device") or []).rstrip(b"\0").decode(errors="ignore")
            drive = props.get("Drive")
            if device and drive and drive != "/":
                by_drive.setdefault(drive, {"disk": os.path.basename(device)})
        out: dict[str, dict] = {}
        for drive, entry in by_drive.items():
            ifaces = objects.get(drive, {})
            info: dict = {"rpm": None, "health": None, "temp": None}
            rate = _unwrap(ifaces.get(f"{_UD}.Drive", {})).get("RotationRate")
            info["rpm"] = rate if isinstance(rate, int) and rate > 0 else None
            ata = ifaces.get(f"{_UD}.Drive.Ata")
            nvme = ifaces.get(f"{_UD}.NVMe.Controller")
            if ata:
                props = _unwrap(ata)
                if props.get("SmartSupported") and props.get("SmartEnabled"):
                    attrs = _busctl("call", _UD, drive, f"{_UD}.Drive.Ata", "SmartGetAttributes", "a{sv}", "0")
                    rows = attrs["data"][0] if isinstance(attrs, dict) and attrs.get("data") else []
                    info["health"] = _ata_health(rows)
                    if info["health"] and props.get("SmartFailing"):
                        info["health"]["level"] = "crit"
                    kelvin = props.get("SmartTemperature") or 0
                    if kelvin > _KELVIN:
                        info["temp"] = {"celsius": round(kelvin - _KELVIN), "warning": None, "critical": None}
            elif nvme:
                props = _unwrap(nvme)
                attrs = _busctl("call", _UD, drive, f"{_UD}.NVMe.Controller", "SmartGetAttributes", "a{sv}", "0")
                values = _unwrap(attrs["data"][0]) if isinstance(attrs, dict) and attrs.get("data") else {}
                if values or props.get("SmartUpdated"):
                    info["health"] = _nvme_health(values, props)
                kelvin = props.get("SmartTemperature") or 0
                if kelvin > _KELVIN:
                    warn, crit = values.get("wctemp") or 0, values.get("cctemp") or 0
                    info["temp"] = {
                        "celsius": round(kelvin - _KELVIN),
                        "warning": round(warn - _KELVIN) if warn > _KELVIN else None,
                        "critical": round(crit - _KELVIN) if crit > _KELVIN else None,
                    }
            out[entry["disk"]] = info
        return out


_udisks = _UDisks()


def _hwmon_temp(disk: str) -> dict | None:
    """nvme / drivetemp hwmon attached to the disk: no D-Bus round trip, refreshed live."""
    roots = [Path(f"/sys/block/{disk}/device")]
    if disk.startswith("nvme"):
        roots.append(Path(f"/sys/block/{disk}/device/device"))
    for root in roots:
        for hw in sorted(root.glob("hwmon/hwmon*")):
            raw = read_int(hw / "temp1_input")
            if raw:
                warn, crit = read_int(hw / "temp1_max"), read_int(hw / "temp1_crit")
                return {
                    "celsius": round(raw / 1000),
                    "warning": round(warn / 1000) if warn and 0 < warn < 150_000 else None,
                    "critical": round(crit / 1000) if crit and 0 < crit < 150_000 else None,
                }
    return None


# ------------------------------------------------------------------ public API

_map_lock = threading.Lock()
_device_by_key: dict[str, str] = {}


def list_drives() -> list[dict]:
    labels, uuids = _by_link("label"), _by_link("uuid")
    groups: dict[tuple[str, str], dict] = {}
    for m in _mounts():
        mount = m["mountpoint"]
        if not usable_mount(m) or mount.startswith(_HIDDEN_PREFIXES):
            continue
        key = (m["source"], m["fstype"])
        best = groups.get(key)
        if best is None or (mount == "/") or (best["mountpoint"] != "/" and len(mount) < len(best["mountpoint"])):
            groups[key] = m
    out: list[dict] = []
    mapping: dict[str, str] = {}
    for m in groups.values():
        mount = m["mountpoint"]
        try:
            st = os.statvfs(mount)
        except OSError:
            continue
        total = st.f_frsize * st.f_blocks
        if total <= 0:
            continue
        free = st.f_frsize * st.f_bavail
        used = max(0, total - st.f_frsize * st.f_bfree)
        name = _block_name(m["source"])
        disk = _disk_of(name) if name else ""
        bus = _bus(disk) if disk else ""
        kind = _kind(m["fstype"], disk, bus)
        rotational = (read_text(f"/sys/block/{disk}/queue/rotational") or "").strip() == "1" if disk else False
        ud = _udisks.get(disk) if disk else {}
        media = ("HDD" if rotational else "SSD") if kind in ("fixed", "removable") and disk else ""
        mapping[mount] = name
        out.append({
            "letter": mount,
            "root": mount,
            "short": "/" if mount == "/" else os.path.basename(mount.rstrip("/")),
            "kind": kind,
            "label": labels.get(name, ""),
            "fs": m["fstype"],
            "serial": uuids.get(name, m["source"]),
            "total": total,
            "free": free,
            "used": used,
            "percent": round(used * 100 / (used + free), 1) if used + free else 0.0,
            "bus": bus,
            "model": _model(disk) if disk else "",
            "media": media,
            "rpm": ud.get("rpm") if media == "HDD" else None,
            "temp": (_hwmon_temp(disk) if disk else None) or ud.get("temp"),
            "health": ud.get("health"),
        })
    out.sort(key=lambda d: (d["kind"] != "fixed", d["root"] != "/", d["root"]))
    with _map_lock:
        _device_by_key.clear()
        _device_by_key.update(mapping)
    return out


def is_mounted(key: str) -> bool:
    with _map_lock:
        return key in _device_by_key


class IoSampler:
    """Per-volume read/write bytes/s, averaged between two consecutive sample() calls."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._prev: tuple[float, dict[str, dict[str, int]]] | None = None

    def sample(self) -> dict[str, dict[str, float]]:
        stats = parse_diskstats(read_text("/proc/diskstats") or "")
        now = time.monotonic()
        with self._lock:
            prev, self._prev = self._prev, (now, stats)
        if prev is None or now <= prev[0]:
            return {}
        dt = now - prev[0]

        def rates(dev: str) -> dict[str, float]:
            a, b = stats.get(dev), prev[1].get(dev)
            if not a or not b:
                return {"read": 0.0, "write": 0.0}
            return {"read": max(0, a["rsect"] - b["rsect"]) * 512 / dt, "write": max(0, a["wsect"] - b["wsect"]) * 512 / dt}

        with _map_lock:
            mapping = dict(_device_by_key)
        out = {key: rates(dev) for key, dev in mapping.items() if dev}
        seen = {dev for dev in mapping.values() if dev}
        total = [rates(dev) for dev in seen]
        out["TOTAL"] = {"read": sum(r["read"] for r in total), "write": sum(r["write"] for r in total)}
        return out

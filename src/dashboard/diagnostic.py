# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

"""Hardware diagnostic a user can send when a sensor is missing or wrong.

It records what each source found on this PC: the raw hwmon chips, the DRM cards, NVML and
what Dashboard finally published. Nothing personal goes in: no user or host name, serial
number, MAC or IP address. Free text that could carry them (paths, labels) is scrubbed.
Runs in the agent, so under Flatpak it sees the host.
"""
from __future__ import annotations

import os
import platform
import re
import socket
import sys
import time
from pathlib import Path

from dashboard.readutil import read_text

SCHEMA = 1
_DMI = Path("/sys/class/dmi/id")
_HWMON = Path("/sys/class/hwmon")
_DRM = Path("/sys/class/drm")
_OS_RELEASE = Path("/etc/os-release")
# Maker, model and firmware tell a laptop's embedded controller apart. Never the serials or uuid.
_DMI_FIELDS = (
    "sys_vendor", "product_name", "product_family", "product_version",
    "board_vendor", "board_name", "bios_vendor", "bios_version", "bios_date",
)
_OS_FIELDS = ("PRETTY_NAME", "ID", "VERSION_ID")
_HWMON_FILE = re.compile(r"^(temp|fan|in|power|curr|energy|pwm|freq)\d*(_[a-z_]+)?$")
_DRM_FILES = (
    "vendor", "device", "subsystem_vendor", "subsystem_device", "boot_vga", "gpu_busy_percent", "mem_busy_percent",
    "mem_info_vram_total", "mem_info_vram_used", "mem_info_vis_vram_total", "mem_info_vis_vram_used",
    "mem_info_gtt_total", "mem_info_gtt_used", "current_link_speed", "current_link_width",
    "power_dpm_force_performance_level",
)
_MAX_FILES = 256
_MAX_VALUE = 96
_MIN_SECRET = 3
_REDACTED = "<redacted>"


def _value(path: Path) -> str | None:
    text = read_text(path)
    return None if text is None else " ".join(text.split())[:_MAX_VALUE]


def _basename_of(link: Path) -> str:
    try:
        return os.path.basename(os.path.realpath(link)) if link.exists() else ""
    except OSError:
        return ""


def machine(root: Path = _DMI) -> dict:
    return {f: v for f in _DMI_FIELDS if (v := _value(root / f))}


def system(os_release: Path = _OS_RELEASE) -> dict:
    out: dict = {}
    for line in (read_text(os_release) or "").splitlines():
        key, sep, val = line.partition("=")
        if sep and key in _OS_FIELDS:
            out[key] = val.strip().strip('"')
    out["kernel"] = platform.release()
    out["python"] = sys.version.split()[0]
    out["flatpak"] = bool(os.environ.get("FLATPAK_ID")) or Path("/.flatpak-info").exists()
    return out


def hwmon_chips(root: Path = _HWMON) -> list[dict]:
    """Every hwmon chip as the kernel exposes it, before Dashboard filters or renames anything."""
    out: list[dict] = []
    try:
        chips = sorted(root.iterdir(), key=lambda p: (len(p.name), p.name))
    except OSError:
        return out
    for chip in chips:
        try:
            names = sorted(os.listdir(chip))
        except OSError:
            continue
        files = {}
        for name in names:
            if len(files) >= _MAX_FILES:
                break
            if _HWMON_FILE.match(name) and (value := _value(chip / name)) is not None:
                files[name] = value
        out.append({
            "hwmon": chip.name,
            "name": _value(chip / "name") or "",
            "driver": _basename_of(chip / "device" / "driver"),
            "device": _basename_of(chip / "device"),
            "files": files,
        })
    return out


def drm_cards(root: Path = _DRM) -> list[dict]:
    """Every GPU the DRM layer knows, including one Dashboard skips. unique_id is never read."""
    out: list[dict] = []
    try:
        cards = sorted((p for p in root.iterdir() if re.fullmatch(r"card\d+", p.name)), key=lambda p: int(p.name[4:]))
    except OSError:
        return out
    for card in cards:
        dev = card / "device"
        if not dev.exists():
            continue
        hwmon = sorted((dev / "hwmon").glob("hwmon*")) if (dev / "hwmon").is_dir() else []
        files = {f: v for f in _DRM_FILES if (v := _value(dev / f)) is not None}
        for f in ("gt_cur_freq_mhz", "gt_act_freq_mhz", "gt_max_freq_mhz"):
            if (v := _value(card / f)) is not None:
                files[f] = v
        out.append({
            "card": card.name,
            "slot": _basename_of(dev),
            "driver": _basename_of(dev / "driver"),
            "hwmon": _value(hwmon[0] / "name") if hwmon else None,
            "files": files,
        })
    return out


def _gecos_name() -> str:
    try:
        import pwd  # noqa: PLC0415 — POSIX only

        return pwd.getpwuid(os.getuid()).pw_gecos.split(",")[0]
    except (ImportError, KeyError, AttributeError, OSError):
        return ""


def secrets(environ: dict | None = None) -> list[str]:
    """Strings that identify the user or the PC, longest first so a path goes before the name inside it."""
    env = os.environ if environ is None else environ
    found = {_gecos_name()}
    for name in ("USER", "LOGNAME", "HOME"):
        found.add((env.get(name) or "").rstrip("/"))
    try:
        found.add(os.uname().nodename)
    except AttributeError:
        pass
    try:
        found.add(socket.gethostname())
    except OSError:
        pass
    return sorted((s.strip() for s in found if len(s.strip()) >= _MIN_SECRET), key=len, reverse=True)


def scrub(value, hidden: list[str]):
    """Copy of ``value`` with every hidden string replaced, case-insensitively, in keys and values."""
    if isinstance(value, str):
        for secret in hidden:
            value = re.sub(re.escape(secret), _REDACTED, value, flags=re.IGNORECASE)
        return value
    if isinstance(value, dict):
        return {scrub(k, hidden) if isinstance(k, str) else k: scrub(v, hidden) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [scrub(v, hidden) for v in value]
    return value


def _battery(sample: dict | None) -> dict:
    if not sample:
        return {"present": False}
    keep = ("state", "chemistry", "design_mwh", "full_mwh", "health", "cycles")
    return {"present": True, **{k: sample.get(k) for k in keep}}


def build(
    *,
    version: str,
    hw_status: dict,
    sensors: list[dict],
    nvml: dict,
    published_gpus: list[dict],
    fans: list[dict],
    battery: dict | None,
    hidden: list[str],
    now: float | None = None,
    dmi: Path = _DMI,
    hwmon: Path = _HWMON,
    drm: Path = _DRM,
    os_release: Path = _OS_RELEASE,
) -> dict:
    """The whole report, scrubbed. Every input is plain data or a path, so tests can feed their own."""
    stamp = time.gmtime(time.time() if now is None else now)
    report = {
        "schema": SCHEMA,
        "app": "Dashboard",
        "platform": "linux",
        "version": version,
        "created_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", stamp),
        "notice": "No user name, computer name, serial number, MAC or IP address. Sensor values only.",
        "system": system(os_release),
        "machine": machine(dmi),
        "battery": _battery(battery),
        "hwmon": {**hw_status, "chips": hwmon_chips(hwmon), "sensor_count": len(sensors), "sensors": sensors},
        "drm_cards": drm_cards(drm),
        "nvml": nvml,
        "published": {"gpus": published_gpus, "fans": fans},
    }
    return scrub(report, hidden)


def default_name(now: float | None = None) -> str:
    stamp = time.localtime(time.time() if now is None else now)
    return time.strftime("Dashboard-diagnostic-%Y%m%d-%H%M%S.json", stamp)

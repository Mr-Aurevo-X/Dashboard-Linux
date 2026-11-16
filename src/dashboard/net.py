# Copyright (c) 2026 Mr-Aurevo-X. All rights reserved.
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

"""Network adapters + live throughput from /sys/class/net, addresses via rtnetlink, names via udev hwdb."""
from __future__ import annotations

import re
import shutil
import subprocess
import threading
import time
from pathlib import Path

from dashboard import netlink
from dashboard.readutil import read_int, read_text

_ROOT = Path("/sys/class/net")
_IP_TTL_S = 10.0
_WIFI_TTL_S = 10.0
_ARPHRD_ETHER = 1
_VIRTUAL_KINDS = (
    ("bridge", "pont"), ("tun_flags", "tunnel / VPN"), ("bonding", "agrégat"),
)


def _udev(index: int) -> dict[str, str]:
    out: dict[str, str] = {}
    for line in (read_text(f"/run/udev/data/n{index}") or "").splitlines():
        if line.startswith("E:"):
            key, _, value = line[2:].partition("=")
            out[key] = value
    return out


def _type(dev: Path, uevent: str) -> str:
    if (dev / "wireless").is_dir() or (dev / "phy80211").exists():
        return "wifi"
    if "DEVTYPE=wwan" in uevent:
        return "mobile"
    if read_int(dev / "type") == _ARPHRD_ETHER and (dev / "device").exists():
        return "ethernet"
    return "other"


def _description(dev: Path, index: int, physical: bool) -> str:
    props = _udev(index)
    model = props.get("ID_MODEL_FROM_DATABASE", "")
    vendor = props.get("ID_VENDOR_FROM_DATABASE", "")
    if model:
        return model if not vendor or model.startswith(vendor.split()[0]) else f"{vendor.split(',')[0]} {model}"
    if physical:
        driver = (dev / "device" / "driver")
        return driver.resolve().name if driver.exists() else "Adaptateur réseau"
    for attr, label in _VIRTUAL_KINDS:
        if (dev / attr).exists():
            return f"Virtuel ({label})"
    if dev.name.startswith(("wg", "tailscale", "tun", "proton", "nordlynx")):
        return "Virtuel (tunnel / VPN)"
    if dev.name.startswith(("veth", "docker", "br-", "virbr", "vnet")):
        return "Virtuel (conteneur / VM)"
    return "Virtuel"


def _wifi_bitrate(name: str) -> int:
    """`iw` reports the negotiated rate; sysfs has no speed for Wi-Fi."""
    exe = shutil.which("iw")
    if exe is None:
        return 0
    try:
        out = subprocess.run([exe, "dev", name, "link"], capture_output=True, text=True, timeout=2, check=False).stdout
    except (OSError, subprocess.SubprocessError):
        return 0
    rates = [float(m) for m in re.findall(r"(?:rx|tx) bitrate:\s*([\d.]+)\s*MBit/s", out)]
    return int(max(rates) * 1e6) if rates else 0


class NetSampler:
    """Throughput per adapter = byte delta between two consecutive sample() calls."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._prev: dict[str, tuple[float, int, int]] = {}
        self._ips: tuple[float, dict] = (0.0, {})
        self._wifi: dict[str, tuple[float, int]] = {}

    def _ip_map(self) -> dict:
        now = time.monotonic()
        if now - self._ips[0] > _IP_TTL_S:
            try:
                self._ips = (now, netlink.addresses())
            except OSError:
                self._ips = (now, {})
        return self._ips[1]

    def _link_bps(self, dev: Path, kind: str) -> int:
        if kind == "wifi":
            hit = self._wifi.get(dev.name)
            if hit is None or time.monotonic() - hit[0] > _WIFI_TTL_S:
                hit = (time.monotonic(), _wifi_bitrate(dev.name))
                self._wifi[dev.name] = hit
            return hit[1]
        mbps = read_int(dev / "speed")
        return mbps * 1_000_000 if mbps and mbps > 0 else 0

    def sample(self, include_virtual: bool = False) -> list[dict]:
        if not _ROOT.is_dir():
            return []
        with self._lock:
            now = time.monotonic()
            ips = self._ip_map()
            out: list[dict] = []
            for dev in sorted(_ROOT.iterdir()):
                if dev.name == "lo":
                    continue
                uevent = read_text(dev / "uevent") or ""
                physical = (dev / "device").exists()
                operstate = (read_text(dev / "operstate") or "").strip()
                connected = operstate == "up" or (operstate == "unknown" and read_int(dev / "carrier") == 1)
                rx_total = read_int(dev / "statistics" / "rx_bytes") or 0
                tx_total = read_int(dev / "statistics" / "tx_bytes") or 0
                if not physical and not (include_virtual and connected and rx_total + tx_total > 0):
                    continue
                index = read_int(dev / "ifindex") or 0
                kind = _type(dev, uevent)
                rx_bps = tx_bps = 0.0
                prev = self._prev.get(dev.name)
                if prev and now > prev[0]:
                    dt = now - prev[0]
                    rx_bps = max(0, rx_total - prev[1]) / dt
                    tx_bps = max(0, tx_total - prev[2]) / dt
                self._prev[dev.name] = (now, rx_total, tx_total)
                addr = ips.get(index, {})
                out.append({
                    "id": dev.name,
                    "name": dev.name,
                    "description": _description(dev, index, physical),
                    "type": kind,
                    "virtual": not physical,
                    "connected": connected,
                    "link_bps": self._link_bps(dev, kind) if connected else 0,
                    "rx_bps": rx_bps,
                    "tx_bps": tx_bps,
                    "rx_total": rx_total,
                    "tx_total": tx_total,
                    "mac": (read_text(dev / "address") or "").strip().upper(),
                    "ipv4": addr.get("ipv4", []),
                    "ipv6": addr.get("ipv6", [])[:2],
                })
            out.sort(key=lambda a: (not a["connected"], a["virtual"], a["name"].lower()))
            return out

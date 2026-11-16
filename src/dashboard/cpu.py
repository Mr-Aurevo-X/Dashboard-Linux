# Copyright (c) 2026 Mr-Aurevo-X. All rights reserved.
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

"""Live CPU metrics from /proc/stat and cpufreq: utilisation (total + per logical CPU), frequency, kernel share, rates."""
from __future__ import annotations

import threading
import time
from pathlib import Path

from dashboard.parse import parse_loadavg, parse_proc_stat, percents
from dashboard.readutil import read_int, read_text

_CPU_ROOT = Path("/sys/devices/system/cpu")


def nominal_mhz() -> int:
    """Base clock: Intel base_frequency, else ACPI CPPC nominal_freq (AMD), else 0."""
    khz = read_int(_CPU_ROOT / "cpu0" / "cpufreq" / "base_frequency")
    if khz:
        return round(khz / 1000)
    return read_int(_CPU_ROOT / "cpu0" / "acpi_cppc" / "nominal_freq") or 0


def _core_mhz(index: int) -> int:
    """Effective clock (APERF/MPERF average) when the kernel exposes it, else the requested one."""
    base = _CPU_ROOT / f"cpu{index}" / "cpufreq"
    khz = read_int(base / "cpuinfo_avg_freq") or read_int(base / "scaling_cur_freq")
    return round(khz / 1000) if khz else 0


def _uptime() -> int:
    text = read_text("/proc/uptime") or "0"
    try:
        return int(float(text.split()[0]))
    except (ValueError, IndexError):
        return 0


class CpuSampler:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._prev: dict | None = None
        self._prev_t = 0.0
        self._nominal = nominal_mhz()

    def sample(self, totals: dict) -> dict:
        text = read_text("/proc/stat")
        if text is None:
            return {"ok": False, "error": "/proc/stat illisible"}
        with self._lock:
            now = time.monotonic()
            cur = parse_proc_stat(text)
            prev, dt = self._prev, now - self._prev_t
            self._prev, self._prev_t = cur, now
        usage = kernel = 0.0
        if prev and prev["total"] and cur["total"]:
            u, k = percents(prev["total"], cur["total"])
            usage, kernel = u or 0.0, k or 0.0
        cores = []
        for index, fields in enumerate(cur["cpus"]):
            core_usage = 0.0
            if prev and index < len(prev["cpus"]):
                core_usage = percents(prev["cpus"][index], fields)[0] or 0.0
            cores.append({"id": index, "usage": core_usage, "mhz": _core_mhz(index)})
        clocks = [c["mhz"] for c in cores if c["mhz"]]

        def rate(key: str) -> float:
            if not prev or prev.get(key) is None or cur.get(key) is None or dt <= 0:
                return 0.0
            return max(0.0, (cur[key] - prev[key]) / dt)

        load = parse_loadavg(read_text("/proc/loadavg") or "")
        return {
            "ok": True,
            "usage": usage,
            "kernel": kernel,
            "mhz": round(sum(clocks) / len(clocks)) if clocks else 0,
            "nominal_mhz": self._nominal,
            "cores": cores,
            "uptime_s": _uptime(),
            "ctx": rate("ctxt"),
            "intr": rate("intr"),
            "syscalls": load.get("running") or 0,
            "load1": load.get("load1"),
            "temp": None,
            **totals,
        }

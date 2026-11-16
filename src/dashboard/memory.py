# Copyright (c) 2026 Mr-Aurevo-X. All rights reserved.
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

"""Live memory metrics from /proc/meminfo, /proc/vmstat, /proc/swaps and zram / zswap.

Windows terms are mapped to their closest Linux counterpart: modified = Dirty + Writeback,
standby = reclaimable page cache, commit = Committed_AS / CommitLimit, pools = slab.
"""
from __future__ import annotations

import threading
import time
from pathlib import Path

from dashboard.parse import parse_meminfo, parse_swaps
from dashboard.readutil import read_text


def _vmstat() -> dict[str, int]:
    out: dict[str, int] = {}
    for line in (read_text("/proc/vmstat") or "").splitlines():
        key, _, value = line.partition(" ")
        if value.strip().isdigit():
            out[key] = int(value)
    return out


def _zram_bytes() -> int | None:
    """RAM actually used by zram devices (mm_stat field 3, mem_used_total)."""
    total = None
    for dev in Path("/sys/block").glob("zram*"):
        parts = (read_text(dev / "mm_stat") or "").split()
        if len(parts) >= 3 and parts[2].isdigit():
            total = (total or 0) + int(parts[2])
    return total


class MemSampler:
    def __init__(self, installed: int = 0) -> None:
        self._lock = threading.Lock()
        self._installed = installed
        self._prev: tuple[float, dict[str, int]] | None = None
        self._swap_peak: dict[str, int] = {}

    def _rates(self) -> tuple[float, float]:
        now, vm = time.monotonic(), _vmstat()
        with self._lock:
            prev, self._prev = self._prev, (now, vm)
        if prev is None or now <= prev[0]:
            return 0.0, 0.0
        dt = now - prev[0]

        def per_s(key: str) -> float:
            return max(0, vm.get(key, 0) - prev[1].get(key, 0)) / dt

        return per_s("pgmajfault"), per_s("pgfault")

    def _swaps(self) -> list[dict]:
        out = []
        for row in parse_swaps(read_text("/proc/swaps") or ""):
            peak = max(self._swap_peak.get(row["path"], 0), row["used"])
            self._swap_peak[row["path"]] = peak
            out.append({"name": row["path"], "total": row["total"], "used": row["used"], "peak": peak})
        return out

    def sample(self) -> dict:
        m = parse_meminfo(read_text("/proc/meminfo") or "")
        total = m.get("MemTotal", 0)
        if not total:
            return {"ok": False, "error": "/proc/meminfo illisible"}
        avail = m.get("MemAvailable", m.get("MemFree", 0))
        free = m.get("MemFree", 0)
        modified = m.get("Dirty", 0) + m.get("Writeback", 0)
        cache = m.get("Buffers", 0) + m.get("Cached", 0) + m.get("SReclaimable", 0)
        standby = max(0, cache - m.get("Shmem", 0) - modified)
        in_use = max(0, total - free - modified - standby)
        installed = max(self._installed, total)
        zram = _zram_bytes()
        zswap = m.get("Zswap")
        compressed = None if zram is None and not zswap else (zram or 0) + (zswap or 0)
        pages, faults = self._rates()
        return {
            "ok": True,
            "total": total, "installed": installed, "available": avail,
            "used": total - avail, "load": round((total - avail) * 100 / total),
            "composition": {
                "reserved": max(0, installed - total), "in_use": in_use, "modified": modified,
                "standby": standby, "free": free,
            },
            "compressed": compressed,
            "commit": m.get("Committed_AS", 0), "commit_limit": m.get("CommitLimit", 0), "commit_peak": 0,
            "cache": cache,
            "pool_paged": m.get("SReclaimable", 0),
            "pool_nonpaged": m.get("SUnreclaim", 0) + m.get("KernelStack", 0) + m.get("PageTables", 0),
            "pages_sec": pages, "faults_sec": faults, "hard_faults_sec": pages,
            "pagefiles": self._swaps(),
        }

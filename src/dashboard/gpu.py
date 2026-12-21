# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

"""GPU metrics: NVIDIA NVML (libnvidia-ml.so.1 from the driver), AMD / Intel through DRM sysfs + hwmon,
engines and per-process usage from DRM fdinfo (amdgpu, i915, xe) or NVML."""
from __future__ import annotations

import ctypes
import os
import re
import threading
import time
from collections import defaultdict
from pathlib import Path
from typing import Any

from dashboard.readutil import read_int, read_text

_NVML_SUCCESS = 0
_NVML_INSUFFICIENT_SIZE = 7
_TEMP_GPU = 0
_THRESHOLDS = {"shutdown": 0, "slowdown": 1, "gpu_max": 3}
_CLOCKS = {"graphics": 0, "sm": 1, "memory": 2, "video": 3}
_PCIE_TX, _PCIE_RX = 0, 1
_THROTTLE = (
    (0x1, "idle", "Au repos"),
    (0x4, "power", "Limite de puissance"),
    (0x8, "hw_slowdown", "Ralentissement matériel"),
    (0x20, "sw_thermal", "Limite thermique (logiciel)"),
    (0x40, "hw_thermal", "Limite thermique (matériel)"),
    (0x80, "power_brake", "Frein d'alimentation"),
    (0x10, "sync_boost", "Sync boost"),
    (0x2, "app_clocks", "Fréquences applicatives"),
    (0x100, "display", "Horloge d'affichage"),
)
_ENGINE_LABELS = {"3d": "3D", "copy": "Copie", "videodecode": "Décodage vidéo", "videoencode": "Encodage vidéo",
                  "compute": "Calcul", "videoprocessing": "Traitement vidéo"}
_FDINFO_ENGINES = {
    "gfx": "3d", "render": "3d", "rcs": "3d", "compute": "compute", "ccs": "compute",
    "dec": "videodecode", "video": "videodecode", "vcs": "videodecode", "jpeg": "videodecode",
    "enc": "videoencode", "copy": "copy", "bcs": "copy", "sdma": "copy",
    "video-enhance": "videoprocessing", "vecs": "videoprocessing",
}
_VENDORS = {"0x10de": "NVIDIA", "0x1002": "AMD", "0x8086": "Intel"}
_PCIE_GEN = {"2.5": 1, "5.0": 2, "8.0": 3, "16.0": 4, "32.0": 5, "64.0": 6}


class _Utilization(ctypes.Structure):
    _fields_ = [("gpu", ctypes.c_uint), ("memory", ctypes.c_uint)]


class _Memory(ctypes.Structure):
    _fields_ = [("total", ctypes.c_ulonglong), ("free", ctypes.c_ulonglong), ("used", ctypes.c_ulonglong)]


class _ProcInfo(ctypes.Structure):
    _fields_ = [("pid", ctypes.c_uint), ("usedGpuMemory", ctypes.c_ulonglong),
                ("gpuInstanceId", ctypes.c_uint), ("computeInstanceId", ctypes.c_uint)]


class _ProcUtil(ctypes.Structure):
    _fields_ = [("pid", ctypes.c_uint), ("timeStamp", ctypes.c_ulonglong), ("smUtil", ctypes.c_uint),
                ("memUtil", ctypes.c_uint), ("encUtil", ctypes.c_uint), ("decUtil", ctypes.c_uint)]


class _FanSpeedInfo(ctypes.Structure):
    _fields_ = [("version", ctypes.c_uint), ("fan", ctypes.c_uint), ("speed", ctypes.c_uint)]


def _load_nvml() -> Any:
    for name in ("libnvidia-ml.so.1", "libnvidia-ml.so"):
        try:
            return ctypes.CDLL(name)
        except OSError:
            continue
    return None


def _pci_name(slot: str) -> str:
    """lspci-style model name from udev's hwdb properties, e.g. "AD107 [GeForce RTX 4060]"."""
    for line in (read_text(f"/run/udev/data/+pci:{slot}") or "").splitlines():
        if line.startswith("E:ID_MODEL_FROM_DATABASE="):
            return line.split("=", 1)[1]
    return ""


class _Nvml:
    def __init__(self) -> None:
        self.lib: Any = _load_nvml()
        self.ok = bool(self.lib) and self.lib.nvmlInit_v2() == _NVML_SUCCESS
        self.handles: list[ctypes.c_void_p] = []
        self._last_seen: dict[int, int] = {}
        if not self.ok:
            return
        count = ctypes.c_uint(0)
        if self.lib.nvmlDeviceGetCount_v2(ctypes.byref(count)) != _NVML_SUCCESS:
            return
        for i in range(count.value):
            handle = ctypes.c_void_p()
            if self.lib.nvmlDeviceGetHandleByIndex_v2(i, ctypes.byref(handle)) == _NVML_SUCCESS:
                self.handles.append(handle)

    def uint(self, fn: str, handle, *args) -> int | None:
        out = ctypes.c_uint(0)
        func = getattr(self.lib, fn, None)
        if func is None or func(handle, *args, ctypes.byref(out)) != _NVML_SUCCESS:
            return None
        return out.value

    def rc(self, fn: str, handle, *args) -> int | None:
        """Return code of one NVML query (0 = success), or None when the driver lacks the call."""
        func = getattr(self.lib, fn, None)
        if func is None:
            return None
        out = ctypes.c_uint(0)
        return int(func(handle, *args, ctypes.byref(out)))

    def diagnostic(self) -> dict:
        out: dict[str, Any] = {"loaded": bool(self.lib), "init": self.ok, "count": len(self.handles)}
        if not self.ok:
            return out
        out["driver"] = self.text("nvmlSystemGetDriverVersion")
        out["devices"] = [
            {
                "name": self.text("nvmlDeviceGetName", h),
                "power_rc": self.rc("nvmlDeviceGetPowerUsage", h),
                "power_limit_rc": self.rc("nvmlDeviceGetEnforcedPowerLimit", h),
                "temp_rc": self.rc("nvmlDeviceGetTemperature", h, _TEMP_GPU),
                "fan_rc": self.rc("nvmlDeviceGetFanSpeed", h),
                "fans": self.uint("nvmlDeviceGetNumFans", h),
            }
            for h in self.handles
        ]
        return out

    def text(self, fn: str, handle=None, size: int = 96) -> str:
        buf = ctypes.create_string_buffer(size)
        func = getattr(self.lib, fn, None)
        if func is None:
            return ""
        rc = func(buf, size) if handle is None else func(handle, buf, size)
        return buf.value.decode("utf-8", "ignore") if rc == _NVML_SUCCESS else ""

    def _energy(self, handle) -> int | None:
        out = ctypes.c_ulonglong(0)
        func = getattr(self.lib, "nvmlDeviceGetTotalEnergyConsumption", None)
        if func is None or func(handle, ctypes.byref(out)) != _NVML_SUCCESS or not out.value:
            return None
        return out.value

    def _fan_rpm(self, handle, count: int) -> list[float]:
        func = getattr(self.lib, "nvmlDeviceGetFanSpeedRPM", None)
        if func is None:
            return []
        out = []
        for fan in range(count):
            info = _FanSpeedInfo(ctypes.sizeof(_FanSpeedInfo) | (1 << 24), fan, 0)
            if func(handle, ctypes.byref(info)) == _NVML_SUCCESS:
                out.append(float(info.speed))
        return out

    def static(self, h) -> dict:
        lo, hi = ctypes.c_uint(0), ctypes.c_uint(0)
        constraints = self.lib.nvmlDeviceGetPowerManagementLimitConstraints(h, ctypes.byref(lo), ctypes.byref(hi))
        return {
            "name": self.text("nvmlDeviceGetName", h),
            "vbios": self.text("nvmlDeviceGetVbiosVersion", h),
            "driver": self.text("nvmlSystemGetDriverVersion"),
            "fans": self.uint("nvmlDeviceGetNumFans", h) or 0,
            "max_clocks": {k: self.uint("nvmlDeviceGetMaxClockInfo", h, v) or 0 for k, v in _CLOCKS.items()},
            "thresholds": {k: self.uint("nvmlDeviceGetTemperatureThreshold", h, v) for k, v in _THRESHOLDS.items()},
            "power_default_w": (self.uint("nvmlDeviceGetPowerManagementDefaultLimit", h) or 0) / 1000,
            "power_min_w": lo.value / 1000 if constraints == _NVML_SUCCESS else 0,
            "power_max_w": hi.value / 1000 if constraints == _NVML_SUCCESS else 0,
            "pcie_max_gen": self.uint("nvmlDeviceGetMaxPcieLinkGeneration", h) or 0,
            "pcie_max_width": self.uint("nvmlDeviceGetMaxPcieLinkWidth", h) or 0,
        }

    def live(self, h) -> dict:
        util, mem = _Utilization(), _Memory()
        has_util = self.lib.nvmlDeviceGetUtilizationRates(h, ctypes.byref(util)) == _NVML_SUCCESS
        has_mem = self.lib.nvmlDeviceGetMemoryInfo(h, ctypes.byref(mem)) == _NVML_SUCCESS
        enc, dec, period = ctypes.c_uint(0), ctypes.c_uint(0), ctypes.c_uint(0)
        has_enc = self.lib.nvmlDeviceGetEncoderUtilization(h, ctypes.byref(enc), ctypes.byref(period)) == _NVML_SUCCESS
        has_dec = self.lib.nvmlDeviceGetDecoderUtilization(h, ctypes.byref(dec), ctypes.byref(period)) == _NVML_SUCCESS
        reasons = ctypes.c_ulonglong(0)
        reasons_fn = getattr(self.lib, "nvmlDeviceGetCurrentClocksEventReasons", None) or self.lib.nvmlDeviceGetCurrentClocksThrottleReasons
        has_reasons = reasons_fn(h, ctypes.byref(reasons)) == _NVML_SUCCESS
        pstate = ctypes.c_int(-1)
        self.lib.nvmlDeviceGetPerformanceState(h, ctypes.byref(pstate))
        fan_count = self.uint("nvmlDeviceGetNumFans", h) or 0
        fans = [self.uint("nvmlDeviceGetFanSpeed_v2", h, i) for i in range(fan_count)]
        power_mw = self.uint("nvmlDeviceGetPowerUsage", h)
        limit_mw = self.uint("nvmlDeviceGetEnforcedPowerLimit", h)
        rx, tx = self.uint("nvmlDeviceGetPcieThroughput", h, _PCIE_RX), self.uint("nvmlDeviceGetPcieThroughput", h, _PCIE_TX)
        return {
            "usage": util.gpu if has_util else None,
            "mem_ctrl": util.memory if has_util else None,
            "vram_total": mem.total if has_mem else 0,
            "vram_used": mem.used if has_mem else 0,
            "temp": self.uint("nvmlDeviceGetTemperature", h, _TEMP_GPU),
            "power_w": power_mw / 1000 if power_mw is not None else None,
            "power_limit_w": limit_mw / 1000 if limit_mw is not None else None,
            "clocks": {k: self.uint("nvmlDeviceGetClockInfo", h, v) or 0 for k, v in _CLOCKS.items()},
            "fans_pct": [f for f in fans if f is not None],
            "pstate": pstate.value,
            "pcie_gen": self.uint("nvmlDeviceGetCurrPcieLinkGeneration", h) or 0,
            "pcie_width": self.uint("nvmlDeviceGetCurrPcieLinkWidth", h) or 0,
            "encoder": enc.value if has_enc else None,
            "decoder": dec.value if has_dec else None,
            "energy_mj": self._energy(h),
            "throttle": [{"id": key, "label": label, "on": bool(reasons.value & bit)} for bit, key, label in _THROTTLE] if has_reasons else [],
            "sensors": {
                "fan_rpm": self._fan_rpm(h, fan_count),
                "pcie_rx": rx * 1024 if rx is not None else None,
                "pcie_tx": tx * 1024 if tx is not None else None,
            },
        }

    def processes(self, h) -> tuple[dict[int, float], dict[int, int]]:
        """Per-process SM / encoder / decoder load (max of the three) and VRAM."""
        usage: dict[int, float] = {}
        func = getattr(self.lib, "nvmlDeviceGetProcessUtilization", None)
        key = id(h)
        if func is not None:
            count = ctypes.c_uint(0)
            last = ctypes.c_ulonglong(self._last_seen.get(key, 0))
            rc = func(h, None, ctypes.byref(count), last)
            if rc == _NVML_INSUFFICIENT_SIZE and count.value:
                samples = (_ProcUtil * count.value)()
                if func(h, samples, ctypes.byref(count), last) == _NVML_SUCCESS:
                    for s in samples[: count.value]:
                        usage[s.pid] = max(usage.get(s.pid, 0.0), float(max(s.smUtil, s.encUtil, s.decUtil)))
                        self._last_seen[key] = max(self._last_seen.get(key, 0), s.timeStamp)
        vram: dict[int, int] = defaultdict(int)
        for fn in ("nvmlDeviceGetGraphicsRunningProcesses_v3", "nvmlDeviceGetComputeRunningProcesses_v3"):
            func = getattr(self.lib, fn, None)
            if func is None:
                continue
            count = ctypes.c_uint(64)
            procs = (_ProcInfo * 64)()
            if func(h, ctypes.byref(count), procs) != _NVML_SUCCESS:
                continue
            for p in procs[: count.value]:
                if p.usedGpuMemory < (1 << 60):
                    vram[p.pid] = max(vram[p.pid], int(p.usedGpuMemory))
                usage.setdefault(p.pid, 0.0)
        return usage, dict(vram)


def _dpm_mhz(path: Path) -> tuple[int, int]:
    """amdgpu pp_dpm_* table: (current level marked with *, highest level)."""
    current = top = 0
    for line in (read_text(path) or "").splitlines():
        m = re.search(r"(\d+)\s*Mhz", line, re.IGNORECASE)
        if not m:
            continue
        value = int(m.group(1))
        top = max(top, value)
        if line.rstrip().endswith("*"):
            current = value
    return current, top


def _link(dev: Path, prefix: str) -> tuple[int, int]:
    speed = (read_text(dev / f"{prefix}_link_speed") or "").split()
    return _PCIE_GEN.get(speed[0] if speed else "", 0), read_int(dev / f"{prefix}_link_width") or 0


class _DrmCard:
    """One non-NVIDIA DRM card read from sysfs + its hwmon."""

    def __init__(self, card: Path) -> None:
        self.dev = (card / "device").resolve()
        self.card = card
        self.slot = self.dev.name
        self.vendor = _VENDORS.get((read_text(self.dev / "vendor") or "").strip(), "")
        self.driver = os.path.basename(os.path.realpath(self.dev / "driver")) if (self.dev / "driver").exists() else ""
        self.hwmon = next(iter(sorted((self.dev / "hwmon").glob("hwmon*"))), None) if (self.dev / "hwmon").is_dir() else None

    def _hw(self, name: str) -> int | None:
        return read_int(self.hwmon / name) if self.hwmon else None

    def static(self) -> dict:
        _, sclk_max = _dpm_mhz(self.dev / "pp_dpm_sclk")
        _, mclk_max = _dpm_mhz(self.dev / "pp_dpm_mclk")
        if not sclk_max:
            sclk_max = read_int(self.card / "gt_max_freq_mhz") or read_int(self.card / "device" / "tile0" / "gt0" / "freq0" / "max_freq") or 0
        max_gen, max_width = _link(self.dev, "max")
        cap_default, cap_min, cap_max = self._hw("power1_cap_default"), self._hw("power1_cap_min"), self._hw("power1_cap_max")
        crit, emergency = self._hw("temp1_crit"), self._hw("temp1_emergency")
        return {
            "name": _pci_name(self.slot) or f"{self.vendor} {self.driver}".strip(),
            "vbios": (read_text(self.dev / "vbios_version") or "").strip(),
            "driver": self.driver,
            "fans": 1 if self._hw("fan1_input") is not None else 0,
            "max_clocks": {"graphics": sclk_max, "sm": 0, "memory": mclk_max, "video": 0},
            "thresholds": {
                "slowdown": crit // 1000 if crit else None,
                "shutdown": emergency // 1000 if emergency else None,
                "gpu_max": None,
            },
            "power_default_w": (cap_default or 0) / 1e6,
            "power_min_w": (cap_min or 0) / 1e6,
            "power_max_w": (cap_max or 0) / 1e6,
            "pcie_max_gen": max_gen,
            "pcie_max_width": max_width,
        }

    def live(self, engines: dict[str, float]) -> dict:
        sclk, _ = _dpm_mhz(self.dev / "pp_dpm_sclk")
        mclk, _ = _dpm_mhz(self.dev / "pp_dpm_mclk")
        if not sclk:
            sclk = read_int(self.card / "gt_act_freq_mhz") or read_int(self.card / "gt_cur_freq_mhz") or 0
        busy = read_int(self.dev / "gpu_busy_percent")
        temp = self._hw("temp1_input")
        power = self._hw("power1_average") or self._hw("power1_input")
        cap = self._hw("power1_cap")
        pwm = self._hw("pwm1")
        gen, width = _link(self.dev, "current")
        return {
            "usage": busy if busy is not None else round(engines.get("3d", 0.0)),
            "mem_ctrl": read_int(self.dev / "mem_busy_percent"),
            "vram_total": read_int(self.dev / "mem_info_vram_total") or 0,
            "vram_used": read_int(self.dev / "mem_info_vram_used") or 0,
            # GTT: system RAM the GPU maps, what Windows calls shared GPU memory (amdgpu only).
            "vram_shared_total": read_int(self.dev / "mem_info_gtt_total") or 0,
            "vram_shared_used": read_int(self.dev / "mem_info_gtt_used"),
            "temp": round(temp / 1000) if temp else None,
            "power_w": power / 1e6 if power else None,
            "power_limit_w": cap / 1e6 if cap else None,
            "clocks": {"graphics": sclk, "sm": 0, "memory": mclk, "video": 0},
            "fans_pct": [round(pwm * 100 / 255)] if pwm is not None else [],
            "pstate": -1,
            "pcie_gen": gen,
            "pcie_width": width,
            "encoder": round(engines["videoencode"]) if "videoencode" in engines else None,
            "decoder": round(engines["videodecode"]) if "videodecode" in engines else None,
            "energy_mj": None,
            "throttle": [],
            "sensors": {},
        }


class _FdInfo:
    """DRM client stats (drm-engine-* ns counters, drm-memory-vram) from /proc/<pid>/fdinfo."""

    def __init__(self) -> None:
        self._prev: dict[tuple[int, str, str], int] = {}
        self._prev_t = 0.0

    def sample(self, slots: set[str]) -> tuple[dict[str, dict[str, float]], dict[int, float], dict[int, int]]:
        now = time.monotonic()
        dt_ns = (now - self._prev_t) * 1e9 if self._prev_t else 0.0
        cur: dict[tuple[int, str, str], int] = {}
        engines: dict[str, dict[str, float]] = defaultdict(lambda: defaultdict(float))
        usage: dict[int, float] = defaultdict(float)
        vram: dict[int, int] = defaultdict(int)
        for entry in os.scandir("/proc"):
            if not entry.name.isdigit():
                continue
            pid = int(entry.name)
            fd_dir = f"/proc/{pid}/fd"
            try:
                fds = os.listdir(fd_dir)
            except OSError:
                continue
            clients: set[str] = set()
            for fd in fds:
                try:
                    if not os.readlink(f"{fd_dir}/{fd}").startswith("/dev/dri/"):
                        continue
                except OSError:
                    continue
                info = self._parse(read_text(f"/proc/{pid}/fdinfo/{fd}") or "")
                client, slot = info.pop("drm-client-id", ""), info.pop("drm-pdev", "")
                if not client or client in clients or (slots and slot not in slots):
                    continue
                clients.add(client)
                for key, value in info.items():
                    if key.startswith("drm-engine-") and not key.startswith("drm-engine-capacity"):
                        kind = _FDINFO_ENGINES.get(re.sub(r"\d+$", "", key[11:]).rstrip("_"))
                        if kind is None:
                            continue
                        ns = int(value.split()[0])
                        ck = (pid, client, key)
                        cur[ck] = ns
                        prev = self._prev.get(ck)
                        if prev is not None and dt_ns > 0:
                            pct = min(100.0, max(0.0, (ns - prev) / dt_ns * 100))
                            engines[slot][kind] += pct
                            usage[pid] = max(usage[pid], pct)
                    elif key in ("drm-memory-vram", "drm-resident-vram0", "drm-total-local0"):
                        parts = value.split()
                        scale = {"KiB": 1024, "MiB": 1024**2, "GiB": 1024**3}.get(parts[1] if len(parts) > 1 else "", 1)
                        vram[pid] += int(parts[0]) * scale
        self._prev, self._prev_t = cur, now
        return (
            {slot: {k: min(100.0, v) for k, v in e.items()} for slot, e in engines.items()},
            dict(usage),
            dict(vram),
        )

    @staticmethod
    def _parse(text: str) -> dict[str, str]:
        out = {}
        for line in text.splitlines():
            key, sep, value = line.partition(":")
            if sep and key.startswith("drm-"):
                out[key] = value.strip()
        return out


class GpuSampler:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._nvml = _Nvml()
        self._nv_static = [self._nvml.static(h) for h in self._nvml.handles] if self._nvml.ok else []
        drm = [Path(p) for p in sorted(Path("/sys/class/drm").glob("card[0-9]*")) if re.fullmatch(r"card\d+", p.name)]
        cards = [_DrmCard(c) for c in drm if (c / "device").exists()]
        # Discrete first (has its own VRAM), integrated after; NVIDIA comes from NVML instead.
        self._drm = sorted(
            (c for c in cards if c.vendor != "NVIDIA" or not self._nvml.ok),
            key=lambda c: -(read_int(c.dev / "mem_info_vram_total") or 0),
        )
        self._drm_static = [c.static() for c in self._drm]
        self._fdinfo = _FdInfo()
        self._energy_base: dict[int, int] = {}

    def diagnostic(self) -> dict:
        """What NVML answered on this PC, return codes included, for the hardware diagnostic."""
        with self._lock:
            return self._nvml.diagnostic()

    def sample(self, detailed: bool, names: dict[int, str]) -> dict:
        with self._lock:
            slots = {c.slot for c in self._drm}
            engines_by_slot, fd_usage, fd_vram = self._fdinfo.sample(slots) if detailed and self._drm else ({}, {}, {})
            gpus: list[dict] = []
            proc_usage: dict[int, float] = dict(fd_usage)
            proc_vram: dict[int, int] = dict(fd_vram)
            engines: list[dict] = []
            for index, (handle, static) in enumerate(zip(self._nvml.handles, self._nv_static, strict=True)):
                live = self._nvml.live(handle)
                energy = live.pop("energy_mj")
                if energy:
                    self._energy_base.setdefault(index, energy)
                    live["energy_wh"] = (energy - self._energy_base[index]) / 3_600_000
                gpus.append({**static, **live, "vendor": "NVIDIA", "source": "nvml"})
                if detailed and index == 0:
                    usage, vram = self._nvml.processes(handle)
                    proc_usage.update(usage)
                    proc_vram.update(vram)
                    engines = [{"id": "3d", "label": "3D", "usage": float(live["usage"] or 0)}]
                    engines += [{"id": k, "label": _ENGINE_LABELS[k], "usage": float(live[f] or 0)}
                                for k, f in (("videodecode", "decoder"), ("videoencode", "encoder")) if live[f] is not None]
            for card, static in zip(self._drm, self._drm_static, strict=True):
                card_engines = engines_by_slot.get(card.slot, {})
                gpus.append({**static, **card.live(card_engines), "vendor": card.vendor, "source": "drm"})
                if detailed and len(gpus) == 1:
                    engines = [
                        {"id": k, "label": _ENGINE_LABELS[k], "usage": v}
                        for k, v in sorted(card_engines.items(), key=lambda kv: (kv[0] != "3d", kv[0]))
                    ]
        out: dict = {"ok": True, "nvml": self._nvml.ok and bool(self._nvml.handles), "gpus": gpus}
        if detailed:
            procs: list[dict[str, Any]] = [
                {"pid": pid, "name": names.get(pid, f"pid {pid}"), "usage": proc_usage.get(pid, 0.0), "vram": proc_vram.get(pid, 0)}
                for pid in set(proc_usage) | set(proc_vram)
                if pid and (proc_usage.get(pid, 0.0) >= 0.1 or proc_vram.get(pid, 0) > 0)
            ]
            procs.sort(key=lambda p: (-p["usage"], -p["vram"]))
            out["engines"] = engines
            out["procs"] = procs[:12]
        return out

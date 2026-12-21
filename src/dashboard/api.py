# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

"""Backend API: same methods and payload shapes as the Windows host, so ui/ runs unchanged."""
from __future__ import annotations

import shutil
import subprocess
import threading

from dashboard import (
    battery,
    connmon,
    cpu,
    diagnostic,
    drives,
    gpu,
    hwsensors,
    memory,
    net,
    procs,
    sysinfo,
)
from dashboard.paths import geo_dir, read_version, user_dir

_KEEP = ("pid", "name", "cpu", "private_ws", "working_set", "threads", "handles")


class Api:
    METHODS = frozenset({
        "list_drives", "disk_io", "net_stats", "system_info", "sys_stats", "kill_process", "conn_stats",
        "close_connection", "import_blacklist_text", "clear_blacklist", "open_drive", "get_version",
        "diagnostic_report",
    })

    def __init__(self) -> None:
        self._io = drives.IoSampler()
        self._net = net.NetSampler()
        self._cpu = cpu.CpuSampler()
        self._procs = procs.ProcessSampler()
        self._gpu = gpu.GpuSampler()
        self._hw = hwsensors.HardwareMonitor()
        installed = sum(m["size_mb"] * 1024 * 1024 for m in sysinfo.static_info()["memory"]["modules"])
        self._mem = memory.MemSampler(installed)
        self._conn: connmon.ConnectionMonitor | None = None
        self._conn_lock = threading.Lock()

    def _monitor(self) -> connmon.ConnectionMonitor:
        with self._conn_lock:
            if self._conn is None:
                self._conn = connmon.ConnectionMonitor(geo_dir(), user_dir() / "blacklist.txt")
            return self._conn

    def list_drives(self) -> dict:
        try:
            return {"ok": True, "drives": drives.list_drives()}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "error": str(exc), "drives": []}

    def disk_io(self) -> dict:
        try:
            return {"ok": True, "io": self._io.sample()}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "error": str(exc), "io": {}}

    def net_stats(self, include_virtual: bool = False) -> dict:
        try:
            return {"ok": True, "adapters": self._net.sample(bool(include_virtual))}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "error": str(exc), "adapters": []}

    def system_info(self) -> dict:
        try:
            return {"ok": True, **sysinfo.static_info()}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "error": str(exc)}

    def sys_stats(self, view: str = "") -> dict:
        """One poll for every hardware tab; `view` adds the heavy per-process tables of the visible tab."""
        try:
            hw = self._hw
            hw.refresh()
            plist = self._procs.sample()
            gpu_res = self._gpu.sample(view == "gpu", {p["pid"]: p["name"] for p in plist})
            gpu_sensors = hw.gpu()
            for g in gpu_res.get("gpus", []):
                for key, value in g.pop("sensors", {}).items():
                    if value not in (None, []) and gpu_sensors.get(key) in (None, []):
                        gpu_sensors[key] = value
            res = {
                "ok": True,
                "cpu": self._cpu.sample(procs.totals(plist)),
                "mem": self._mem.sample(),
                "gpu": gpu_res,
                "battery": battery.sample(),
                "sensors": {
                    **hw.status(),
                    "cpu": hw.cpu(),
                    "memory": hw.memory(),
                    "gpu": gpu_sensors,
                    "fans": hw.fans(),
                    "temps": hw.temperatures(),
                    "voltages": hw.voltages(),
                },
                "admin": True,
            }
            if view == "cpu":
                res["top_cpu"] = [
                    {**{k: p[k] for k in _KEEP}, "protected": procs.is_protected(p["pid"], p["name"], p["ppid"])}
                    for p in procs.top(plist, "cpu", 12)
                ]
            elif view == "memory":
                res["top_mem"] = [{k: p[k] for k in _KEEP} for p in procs.top(plist, "private_ws", 12)]
            return res
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "error": str(exc)}

    def diagnostic_report(self) -> dict:
        """The scrubbed hardware report; the shell asks where to save it and writes it."""
        try:
            hw = self._hw
            hw.refresh()
            gpus = self._gpu.sample(False, {}).get("gpus", [])
            fans = hw.fans()
            sensors = hw.sensors()
            report = diagnostic.build(
                version=read_version(),
                hw_status=hw.status(),
                sensors=sensors,
                nvml=self._gpu.diagnostic(),
                published_gpus=gpus,
                fans=fans,
                battery=battery.sample(),
                hidden=diagnostic.secrets(),
            )
            return {"ok": True, "report": report, "sensors": len(sensors), "gpus": len(gpus), "fans": len(fans)}
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "error": str(exc)}

    def kill_process(self, pid: int, name: str) -> dict:
        try:
            return procs.terminate(int(pid), str(name))
        except (TypeError, ValueError) as exc:
            return {"ok": False, "error": str(exc)}

    def conn_stats(self, resolve: bool = False) -> dict:
        try:
            return self._monitor().stats(bool(resolve))
        except Exception as exc:  # noqa: BLE001
            return {"ok": False, "error": str(exc)}

    def close_connection(self, local_port: int, remote: str, remote_port: int) -> dict:
        try:
            return self._monitor().close(int(local_port), str(remote), int(remote_port))
        except (TypeError, ValueError) as exc:
            return {"ok": False, "error": str(exc)}

    def import_blacklist_text(self, text: str) -> dict:
        try:
            return {"ok": True, "count": self._monitor().blacklist.import_text(str(text))}
        except (OSError, ValueError) as exc:
            return {"ok": False, "error": str(exc)}

    def clear_blacklist(self, _confirm: bool = False) -> dict:
        try:
            self._monitor().blacklist.clear()
            return {"ok": True, "count": 0}
        except OSError as exc:
            return {"ok": False, "error": str(exc)}

    def open_drive(self, letter: str = "") -> dict:
        key = str(letter or "")
        if not drives.is_mounted(key) and not any(d["root"] == key for d in drives.list_drives()):
            return {"ok": False, "error": "volume non monté"}
        exe = shutil.which("xdg-open")
        if exe is None:
            return {"ok": False, "error": "xdg-open introuvable"}
        try:
            subprocess.Popen([exe, key], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,  # noqa: S603
                             stderr=subprocess.DEVNULL, start_new_session=True)
            return {"ok": True}
        except OSError as exc:
            return {"ok": False, "error": str(exc)}

    def get_version(self) -> dict:
        return {"ok": True, "version": read_version()}

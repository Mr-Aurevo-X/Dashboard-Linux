# Copyright (c) 2026 Mr-Aurevo-X. All rights reserved.
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

"""Whole-system process snapshot from /proc, CPU % by delta (share of the whole machine, like Windows)."""
from __future__ import annotations

import os
import signal
import threading
import time

from dashboard.parse import parse_pid_stat
from dashboard.readutil import read_text

_KTHREADD = 2
_PROTECTED = frozenset({
    "systemd", "init", "dbus-daemon", "dbus-broker", "Xorg", "Xwayland", "kwin_wayland", "kwin_x11",
    "gnome-shell", "plasmashell", "sddm", "gdm", "lightdm", "pipewire", "wireplumber", "pulseaudio",
    "systemd-logind", "NetworkManager", "polkitd", "cinnamon", "muffin", "xdg-desktop-portal",
    # Under Flatpak the window lives in another PID namespace, so it is not among the agent's ancestors.
    "bwrap", "flatpak-spawn", "flatpak-session-helper", "xdg-dbus-proxy", "WebKitWebProcess", "WebKitNetworkProcess",
})

try:
    _CLK = os.sysconf("SC_CLK_TCK")
    _PAGE = os.sysconf("SC_PAGE_SIZE")
except (AttributeError, OSError, ValueError):
    _CLK, _PAGE = 100, 4096


_GENERIC_COMM = frozenset({"MainThread", "main", "Main"})


def process_name(pid: int, comm: str) -> str:
    """comm is truncated to 15 chars: prefer the executable basename when it starts the same way.
    Some runtimes (Node, Chromium) rename their main thread, so a generic comm also yields to the executable."""
    raw = read_text(f"/proc/{pid}/cmdline")
    if raw:
        base = raw.split("\0", 1)[0].rsplit("/", 1)[-1]
        if base and (base.startswith(comm) or comm in _GENERIC_COMM):
            return base
    return comm


def _statm(pid: int) -> tuple[int, int]:
    """(resident, shared) in bytes."""
    parts = (read_text(f"/proc/{pid}/statm") or "").split()
    try:
        return int(parts[1]) * _PAGE, int(parts[2]) * _PAGE
    except (IndexError, ValueError):
        return 0, 0


def fd_count(pid: int) -> int:
    try:
        return len(os.listdir(f"/proc/{pid}/fd"))
    except OSError:
        return 0


class ProcessSampler:
    """CPU % = Δticks / (Δwall × logical CPUs), keyed by (pid, starttime) to survive PID reuse."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._prev: dict[tuple[int, int], int] = {}
        self._names: dict[tuple[int, int], str] = {}
        self._prev_t = 0.0
        self._ncpu = os.cpu_count() or 1

    def sample(self) -> list[dict]:
        with self._lock:
            now = time.monotonic()
            dt = now - self._prev_t if self._prev_t else 0.0
            cur: dict[tuple[int, int], int] = {}
            names: dict[tuple[int, int], str] = {}
            out: list[dict] = []
            for entry in os.scandir("/proc"):
                if not entry.name.isdigit():
                    continue
                pid = int(entry.name)
                st = parse_pid_stat(read_text(f"/proc/{pid}/stat") or "")
                if st is None:
                    continue
                key = (pid, st["starttime"])
                cur[key] = st["ticks"]
                name = self._names.get(key) or process_name(pid, st["comm"])
                names[key] = name
                prev = self._prev.get(key)
                delta = st["ticks"] - prev if prev is not None else 0
                cpu = min(100.0, max(0.0, delta / _CLK / dt / self._ncpu * 100)) if dt > 0 else 0.0
                kernel = pid == _KTHREADD or st["ppid"] == _KTHREADD
                resident, shared = (0, 0) if kernel else _statm(pid)
                out.append({
                    "pid": pid, "ppid": st["ppid"], "name": name, "kernel": kernel, "cpu": cpu,
                    "threads": st["threads"], "handles": 0,
                    "working_set": resident, "private_ws": max(0, resident - shared),
                })
            self._prev, self._names, self._prev_t = cur, names, now
        return out


def top(procs: list[dict], key: str, n: int = 12) -> list[dict]:
    rows = sorted((p for p in procs if not p["kernel"]), key=lambda p: -p[key])[:n]
    for p in rows:
        p["handles"] = fd_count(p["pid"])
    return rows


def _ancestors() -> set[int]:
    """The agent and every parent up to init: killing one of them would close the Dashboard."""
    out: set[int] = set()
    pid = os.getpid()
    while pid > 1 and pid not in out:
        out.add(pid)
        st = parse_pid_stat(read_text(f"/proc/{pid}/stat") or "")
        if st is None:
            break
        pid = st["ppid"]
    return out


def is_protected(pid: int, name: str, ppid: int = 0) -> bool:
    return pid <= 1 or ppid == _KTHREADD or pid in _ancestors() or name in _PROTECTED


def terminate(pid: int, name: str) -> dict:
    """SIGTERM `pid` only if it still runs under `name` and is not critical.
    The pidfd pins the process, so the check and the signal target the same one even if the PID is reused."""
    try:
        pidfd = os.pidfd_open(pid)
    except ProcessLookupError:
        return {"ok": False, "error": "Processus déjà terminé."}
    except OSError as exc:
        return {"ok": False, "error": str(exc)}
    try:
        st = parse_pid_stat(read_text(f"/proc/{pid}/stat") or "")
        if st is None:
            return {"ok": False, "error": "Processus déjà terminé."}
        current = process_name(pid, st["comm"])
        if current != name:
            return {"ok": False, "error": "Le PID a changé de programme, action annulée."}
        if is_protected(pid, current, st["ppid"]):
            return {"ok": False, "error": f"{current} est protégé (processus système ou Dashboard)."}
        signal.pidfd_send_signal(pidfd, signal.SIGTERM)
    except ProcessLookupError:
        return {"ok": False, "error": "Processus déjà terminé."}
    except PermissionError:
        return {"ok": False, "error": "Accès refusé : processus d'un autre utilisateur ou de root."}
    finally:
        os.close(pidfd)
    return {"ok": True}


def totals(plist: list[dict]) -> dict:
    """Processes, threads, open file descriptors (Linux's closest match to Windows handles)."""
    fds = (read_text("/proc/sys/fs/file-nr") or "0").split()
    return {
        "processes": len(plist),
        "threads": sum(p["threads"] for p in plist),
        "handles": int(fds[0]) if fds and fds[0].isdigit() else 0,
    }

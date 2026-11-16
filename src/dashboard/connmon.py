# Copyright (c) 2026 Mr-Aurevo-X. All rights reserved.
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

"""Connection monitor: sock_diag socket tables (per-connection TCP byte counters, no packet capture)
+ GeoLite2 + reverse DNS + IP blacklist."""
from __future__ import annotations

import ipaddress
import os
import pwd
import socket
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path

from dashboard import mmdb, netlink
from dashboard.parse import parse_pid_stat
from dashboard.procs import process_name
from dashboard.readutil import read_text
from dashboard.services import service_for

_MAX_ROWS = 400
_PROTO_NAME = {socket.IPPROTO_TCP: "tcp", socket.IPPROTO_UDP: "udp"}
_SKIP_STATES = {"LISTEN", "CLOSED"}
_CLOSED_STATES = {"TIME_WAIT", "CLOSED", "CLOSING", "LAST_ACK", "FIN_WAIT1", "FIN_WAIT2"}
_CLOSED_TTL_S = 60.0
_INODE_SCAN_S = 2.0
_BLACKLIST_MAX_BYTES = 16 * 1024 * 1024


@lru_cache(maxsize=256)
def _user(uid: int) -> str:
    try:
        return pwd.getpwuid(uid).pw_name
    except KeyError:
        return str(uid)


@lru_cache(maxsize=8192)
def _ip_info(text: str) -> tuple[bool, bool]:
    """(is_local_or_private, is_loopback_or_unspecified)"""
    addr = ipaddress.ip_address(text)
    return bool(addr.is_private or addr.is_link_local or addr.is_multicast), bool(addr.is_loopback or addr.is_unspecified)


class Blacklist:
    def __init__(self, path: Path) -> None:
        self.path = path
        self._lock = threading.Lock()
        self._exact: set[str] = set()
        self._nets: list = []
        self.contains = lru_cache(maxsize=16384)(self._contains)
        self.load()

    def load(self) -> None:
        exact: set[str] = set()
        nets: list = []
        if self.path.is_file():
            for line in self.path.read_text(encoding="utf-8", errors="ignore").splitlines():
                item = line.split("#", 1)[0].strip()
                if not item:
                    continue
                try:
                    if "/" in item:
                        nets.append(ipaddress.ip_network(item, strict=False))
                    else:
                        exact.add(str(ipaddress.ip_address(item)))
                except ValueError:
                    continue
        with self._lock:
            self._exact, self._nets = exact, nets
        self.contains.cache_clear()

    @property
    def count(self) -> int:
        return len(self._exact) + len(self._nets)

    def _contains(self, ip: str) -> bool:
        with self._lock:
            if ip in self._exact:
                return True
            addr = ipaddress.ip_address(ip)
            return any(addr in n for n in self._nets if n.version == addr.version)

    def import_text(self, text: str) -> int:
        """The shell reads the picked file (it may only be reachable through the document portal)."""
        if len(text) > _BLACKLIST_MAX_BYTES:
            raise ValueError("fichier trop volumineux (16 Mo max)")
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        tmp.write_text(text, encoding="utf-8")
        tmp.replace(self.path)
        self.load()
        return self.count

    def clear(self) -> None:
        if self.path.is_file():
            self.path.unlink()
        self.load()


class ReverseDns:
    def __init__(self) -> None:
        self._pool = ThreadPoolExecutor(max_workers=4, thread_name_prefix="rdns")
        self._cache: dict[str, str] = {}
        self._pending: set[str] = set()
        self._lock = threading.Lock()

    def get(self, ip: str) -> str:
        with self._lock:
            if ip in self._cache:
                return self._cache[ip]
            if ip not in self._pending:
                self._pending.add(ip)
                self._pool.submit(self._resolve, ip)
        return ""

    def _resolve(self, ip: str) -> None:
        try:
            name = socket.gethostbyaddr(ip)[0]
        except (OSError, UnicodeError):
            name = ""
        with self._lock:
            self._cache[ip] = name
            self._pending.discard(ip)


class _SocketOwners:
    """socket inode → pid, from /proc/<pid>/fd links. Only the user's own processes are readable."""

    def __init__(self) -> None:
        self._map: dict[int, int] = {}
        self._at = 0.0
        self._names: dict[int, str] = {}

    def pid(self, inodes: set[int]) -> dict[int, int]:
        missing = {i for i in inodes if i and i not in self._map}
        if missing and time.monotonic() - self._at > _INODE_SCAN_S:
            self._scan()
        return self._map

    def _scan(self) -> None:
        self._at = time.monotonic()
        found: dict[int, int] = {}
        for entry in os.scandir("/proc"):
            if not entry.name.isdigit():
                continue
            fd_dir = f"/proc/{entry.name}/fd"
            try:
                fds = os.listdir(fd_dir)
            except OSError:
                continue
            for fd in fds:
                try:
                    link = os.readlink(f"{fd_dir}/{fd}")
                except OSError:
                    continue
                if link.startswith("socket:["):
                    found[int(link[8:-1])] = int(entry.name)
        self._map = found
        self._names = {}

    def name(self, pid: int) -> str:
        if pid not in self._names:
            st = parse_pid_stat(read_text(f"/proc/{pid}/stat") or "")
            self._names[pid] = process_name(pid, st["comm"]) if st else f"pid {pid}"
        return self._names[pid]


class ConnectionMonitor:
    def __init__(self, geo_dir: Path, blacklist_path: Path) -> None:
        self.geo = mmdb.Geo(geo_dir)
        self.blacklist = Blacklist(blacklist_path)
        self.owners = _SocketOwners()
        self.rdns = ReverseDns()
        self._lock = threading.Lock()
        self._prev: dict[tuple, tuple[int, int]] = {}
        self._prev_t = 0.0
        self._pid_by_key: dict[tuple, int] = {}
        self._closed_since: dict[tuple, float] = {}

    def _rows(self) -> dict[tuple, dict]:
        rows: dict[tuple, dict] = {}
        raw = [(socket.IPPROTO_TCP, r) for r in netlink.sockets(socket.IPPROTO_TCP)]
        raw += [(socket.IPPROTO_UDP, r) for r in netlink.sockets(socket.IPPROTO_UDP) if r["remote_port"]]
        owners = self.owners.pid({r["inode"] for _, r in raw})
        for proto, r in raw:
            if r["state"] in _SKIP_STATES or _ip_info(r["remote_ip"])[1]:
                continue
            key = (proto, r["local_port"], r["remote_ip"], r["remote_port"])
            pid = owners.get(r["inode"]) or self._pid_by_key.get(key)
            if pid:
                self._pid_by_key[key] = pid
            rows[key] = {"state": r["state"], "pid": pid, "uid": r["uid"], "rx": r["rx"], "tx": r["tx"]}
        return rows

    def stats(self, resolve: bool = True) -> dict:
        with self._lock:
            now = time.monotonic()
            dt = now - self._prev_t if self._prev_t else 0.0
            rows = self._rows()
            prev, cur = self._prev, {}
            conns: list[dict] = []
            for key, meta in rows.items():
                proto, lport, rip, rport = key
                if meta["state"] in _CLOSED_STATES:
                    if now - self._closed_since.setdefault(key, now) > _CLOSED_TTL_S:
                        continue
                else:
                    self._closed_since.pop(key, None)
                rx_total, tx_total = meta["rx"], meta["tx"]
                cur[key] = (rx_total, tx_total)
                p_rx, p_tx = prev.get(key, (rx_total, tx_total))
                rx_bps = max(0, rx_total - p_rx) / dt if dt else 0.0
                tx_bps = max(0, tx_total - p_tx) / dt if dt else 0.0
                private, _ = _ip_info(rip)
                code, country, org = ("", "", "Réseau local") if private else self.geo.lookup(ipaddress.ip_address(rip).packed)
                pid = meta["pid"]
                if pid:
                    program = self.owners.name(pid)
                elif meta["state"] in _CLOSED_STATES:
                    program = "(fermée)"
                else:
                    program = f"({_user(meta['uid'])})"
                proto_name = _PROTO_NAME[proto]
                conns.append({
                    "proto": proto_name, "state": meta["state"], "pid": pid or "",
                    "program": program, "local_port": lport,
                    "remote": rip, "rport": rport, "host": self.rdns.get(rip) if resolve else "",
                    "asn": org, "country": code, "country_name": country,
                    "service": service_for(proto_name, rport) or service_for(proto_name, lport),
                    "rx_bps": rx_bps, "tx_bps": tx_bps, "rx_total": rx_total, "tx_total": tx_total,
                    "flagged": self.blacklist.contains(rip),
                    "closable": False,
                })
            self._prev, self._prev_t = cur, now
            self._pid_by_key = {k: v for k, v in self._pid_by_key.items() if k in rows}
            self._closed_since = {k: v for k, v in self._closed_since.items() if k in rows}

        conns.sort(key=lambda c: (not c["flagged"], -(c["rx_bps"] + c["tx_bps"]), c["state"] != "ESTABLISHED", c["program"].lower()))
        return self._summarize(conns)

    def close(self, local_port: int, remote: str, remote_port: int) -> dict:
        return {"ok": False, "error": "Couper une connexion demande les droits root (ss -K) : non pris en charge."}

    def _summarize(self, conns: list[dict]) -> dict:
        programs: dict[str, dict] = {}
        countries: dict[str, dict] = {}
        services: Counter = Counter()
        for c in conns:
            p = programs.setdefault(c["program"], {"name": c["program"], "conns": 0, "rx_bps": 0.0, "tx_bps": 0.0})
            p["conns"] += 1
            p["rx_bps"] += c["rx_bps"]
            p["tx_bps"] += c["tx_bps"]
            if c["country"]:
                k = countries.setdefault(c["country"], {"code": c["country"], "name": c["country_name"], "conns": 0, "bytes": 0})
                k["conns"] += 1
                k["bytes"] += c["rx_total"] + c["tx_total"]
            if c["service"]:
                services[c["service"]] += 1
        prog_list = sorted(programs.values(), key=lambda p: (-(p["rx_bps"] + p["tx_bps"]), -p["conns"]))
        return {
            "ok": True,
            "summary": {
                "tcp": sum(1 for c in conns if c["proto"] == "tcp"),
                "udp": sum(1 for c in conns if c["proto"] == "udp"),
                "programs": len(programs),
                "hosts": len({c["remote"] for c in conns}),
                "countries": len(countries),
                "flagged": sum(1 for c in conns if c["flagged"]),
            },
            "programs": prog_list,
            "countries": sorted(countries.values(), key=lambda k: -k["conns"]),
            "services": [{"name": n, "conns": v} for n, v in services.most_common()],
            "connections": conns[:_MAX_ROWS],
            "capture": {"available": True, "error": "", "packets": 0},
            "geo": self.geo.available,
            "blacklist": {"count": self.blacklist.count},
        }

# Copyright (c) 2026 Mr-Aurevo-X. All rights reserved.
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

"""Minimal netlink dump client (stdlib socket + struct): interface addresses (rtnetlink) and
TCP / UDP sockets with tcp_info byte counters (sock_diag). Unprivileged."""
from __future__ import annotations

import socket
import struct
from collections.abc import Iterator

NETLINK_ROUTE = 0
NETLINK_SOCK_DIAG = 4
_NLM_F_REQUEST = 0x1
_NLM_F_DUMP = 0x300
_NLMSG_ERROR = 2
_NLMSG_DONE = 3
_HDR = struct.Struct("=IHHII")
_RTA = struct.Struct("=HH")

RTM_GETADDR = 22
_IFADDRMSG = struct.Struct("=BBBBI")
_IFA_ADDRESS, _IFA_LOCAL = 1, 2

_SOCK_DIAG_BY_FAMILY = 20
_INET_DIAG_INFO = 2
_DIAG_MSG = struct.Struct("=BBBB")
_DIAG_SOCKID = struct.Struct("!HH16s16s")
_DIAG_TAIL = struct.Struct("=I8sIIIII")
_TCP_BYTES = struct.Struct("=QQ")
_TCPI_BYTES_ACKED = 120

TCP_STATES = {
    1: "ESTABLISHED", 2: "SYN_SENT", 3: "SYN_RCVD", 4: "FIN_WAIT1", 5: "FIN_WAIT2", 6: "TIME_WAIT",
    7: "CLOSED", 8: "CLOSE_WAIT", 9: "LAST_ACK", 10: "LISTEN", 11: "CLOSING",
}


def _align(n: int) -> int:
    return (n + 3) & ~3


def _attrs(data: bytes, off: int) -> Iterator[tuple[int, bytes]]:
    while off + _RTA.size <= len(data):
        length, kind = _RTA.unpack_from(data, off)
        if length < _RTA.size:
            return
        yield kind & 0x3FFF, data[off + _RTA.size : off + length]
        off += _align(length)


def _dump(proto: int, msg_type: int, payload: bytes) -> Iterator[bytes]:
    with socket.socket(socket.AF_NETLINK, socket.SOCK_RAW, proto) as sock:
        sock.settimeout(2.0)
        sock.bind((0, 0))
        sock.send(_HDR.pack(_HDR.size + len(payload), msg_type, _NLM_F_REQUEST | _NLM_F_DUMP, 1, 0) + payload)
        while True:
            data = sock.recv(1 << 16)
            off = 0
            while off + _HDR.size <= len(data):
                length, kind, _flags, _seq, _pid = _HDR.unpack_from(data, off)
                if length < _HDR.size:
                    return
                if kind in (_NLMSG_DONE, _NLMSG_ERROR):
                    return
                yield data[off + _HDR.size : off + length]
                off += _align(length)


def addresses() -> dict[int, dict[str, list[str]]]:
    """ifindex → {"ipv4": [...], "ipv6": [...]} (IPv6 link-local skipped, like the Windows build)."""
    out: dict[int, dict[str, list[str]]] = {}
    for body in _dump(NETLINK_ROUTE, RTM_GETADDR, _IFADDRMSG.pack(socket.AF_UNSPEC, 0, 0, 0, 0)):
        family, _prefix, _flags, _scope, index = _IFADDRMSG.unpack_from(body)
        found: dict[int, bytes] = dict(_attrs(body, _IFADDRMSG.size))
        raw = found.get(_IFA_LOCAL) or found.get(_IFA_ADDRESS)
        if not raw:
            continue
        slot = out.setdefault(index, {"ipv4": [], "ipv6": []})
        if family == socket.AF_INET and len(raw) == 4:
            slot["ipv4"].append(socket.inet_ntop(socket.AF_INET, raw))
        elif family == socket.AF_INET6 and len(raw) == 16:
            text = socket.inet_ntop(socket.AF_INET6, raw)
            if not text.lower().startswith("fe80"):
                slot["ipv6"].append(text)
    return out


def _ip(family: int, raw: bytes) -> str:
    if family == socket.AF_INET:
        return socket.inet_ntop(socket.AF_INET, raw[:4])
    if raw[:12] == b"\0" * 10 + b"\xff\xff":
        return socket.inet_ntop(socket.AF_INET, raw[12:16])
    return socket.inet_ntop(socket.AF_INET6, raw)


def sockets(proto: int) -> list[dict]:
    """All IPv4 + IPv6 sockets of `proto` (IPPROTO_TCP / IPPROTO_UDP) with tcp_info byte counters."""
    rows: list[dict] = []
    for family in (socket.AF_INET, socket.AF_INET6):
        ext = 1 << (_INET_DIAG_INFO - 1) if proto == socket.IPPROTO_TCP else 0
        req = struct.pack("=BBBxI", family, proto, ext, 0xFFFFFFFF) + bytes(48)
        for body in _dump(NETLINK_SOCK_DIAG, _SOCK_DIAG_BY_FAMILY, req):
            fam, state, _timer, _retrans = _DIAG_MSG.unpack_from(body)
            sport, dport, src, dst = _DIAG_SOCKID.unpack_from(body, _DIAG_MSG.size)
            tail_off = _DIAG_MSG.size + _DIAG_SOCKID.size
            _if, _cookie, _exp, _rq, _wq, uid, inode = _DIAG_TAIL.unpack_from(body, tail_off)
            rx = tx = 0
            for kind, value in _attrs(body, tail_off + _DIAG_TAIL.size):
                if kind == _INET_DIAG_INFO and len(value) >= _TCPI_BYTES_ACKED + _TCP_BYTES.size:
                    tx, rx = _TCP_BYTES.unpack_from(value, _TCPI_BYTES_ACKED)
            rows.append({
                "state": TCP_STATES.get(state, "") if proto == socket.IPPROTO_TCP else "",
                "local_ip": _ip(fam, src), "local_port": sport,
                "remote_ip": _ip(fam, dst), "remote_port": dport,
                "uid": uid, "inode": inode, "rx": rx, "tx": tx,
            })
    return rows

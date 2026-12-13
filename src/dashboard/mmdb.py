# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

"""Minimal read-only reader for the MaxMind DB file format (.mmdb), enough for DB-IP Lite Country / ASN lookups.

Pure file reads: no network access."""
from __future__ import annotations

import mmap
import struct
from functools import lru_cache
from pathlib import Path

_METADATA_MARKER = b"\xab\xcd\xefMaxMind.com"
_DATA_SEPARATOR = 16


class MmdbError(Exception):
    pass


class Reader:
    def __init__(self, path: Path) -> None:
        self._file = open(path, "rb")  # noqa: SIM115 — kept open for mmap lifetime
        self._buf = mmap.mmap(self._file.fileno(), 0, access=mmap.ACCESS_READ)
        start = self._buf.rfind(_METADATA_MARKER)
        if start < 0:
            raise MmdbError(f"not an mmdb file: {path}")
        meta_start = start + len(_METADATA_MARKER)
        self._meta, _ = self._decode(meta_start, meta_start)
        self._node_count = int(self._meta["node_count"])
        self._record_size = int(self._meta["record_size"])
        self._ip_version = int(self._meta["ip_version"])
        self._node_bytes = self._record_size * 2 // 8
        self._data_start = self._node_count * self._node_bytes + _DATA_SEPARATOR
        self._ipv4_start = self._find_ipv4_start()

    def close(self) -> None:
        self._buf.close()
        self._file.close()

    def _read_node(self, node: int, bit: int) -> int:
        off = node * self._node_bytes
        b = self._buf
        if self._record_size == 24:
            o = off + 3 * bit
            return (b[o] << 16) | (b[o + 1] << 8) | b[o + 2]
        if self._record_size == 28:
            mid = b[off + 3]
            if bit == 0:
                return ((mid & 0xF0) << 20) | (b[off] << 16) | (b[off + 1] << 8) | b[off + 2]
            return ((mid & 0x0F) << 24) | (b[off + 4] << 16) | (b[off + 5] << 8) | b[off + 6]
        if self._record_size == 32:
            return struct.unpack_from(">I", b, off + 4 * bit)[0]
        raise MmdbError(f"unsupported record size {self._record_size}")

    def _find_ipv4_start(self) -> int:
        if self._ip_version != 6:
            return 0
        node = 0
        for _ in range(96):
            if node >= self._node_count:
                break
            node = self._read_node(node, 0)
        return node

    def lookup(self, packed_ip: bytes) -> dict | None:
        if len(packed_ip) == 16 and packed_ip[:12] == b"\0" * 10 + b"\xff\xff":
            packed_ip = packed_ip[12:]
        if len(packed_ip) == 4:
            node = self._ipv4_start
            bits = 32
        elif self._ip_version == 6:
            node = 0
            bits = 128
        else:
            return None
        for i in range(bits):
            if node >= self._node_count:
                break
            bit = (packed_ip[i >> 3] >> (7 - (i & 7))) & 1
            node = self._read_node(node, bit)
        if node == self._node_count:
            return None
        if node > self._node_count:
            offset = node - self._node_count - _DATA_SEPARATOR
            value, _ = self._decode(self._data_start + offset, self._data_start)
            return value if isinstance(value, dict) else None
        return None

    def _size(self, ctrl: int, pos: int) -> tuple[int, int]:
        size = ctrl & 0x1F
        b = self._buf
        if size < 29:
            return size, pos
        if size == 29:
            return 29 + b[pos], pos + 1
        if size == 30:
            return 285 + ((b[pos] << 8) | b[pos + 1]), pos + 2
        return 65821 + ((b[pos] << 16) | (b[pos + 1] << 8) | b[pos + 2]), pos + 3

    def _decode(self, pos: int, base: int):
        b = self._buf
        ctrl = b[pos]
        pos += 1
        kind = ctrl >> 5
        if kind == 1:
            ss = (ctrl >> 3) & 0x3
            vvv = ctrl & 0x7
            if ss == 0:
                ptr = (vvv << 8) | b[pos]
                pos += 1
            elif ss == 1:
                ptr = ((vvv << 16) | (b[pos] << 8) | b[pos + 1]) + 2048
                pos += 2
            elif ss == 2:
                ptr = ((vvv << 24) | (b[pos] << 16) | (b[pos + 1] << 8) | b[pos + 2]) + 526336
                pos += 3
            else:
                ptr = struct.unpack_from(">I", b, pos)[0]
                pos += 4
            value, _ = self._decode(base + ptr, base)
            return value, pos
        if kind == 0:
            kind = 7 + b[pos]
            pos += 1
        size, pos = self._size(ctrl, pos)
        if kind == 2:
            return b[pos : pos + size].decode("utf-8", "replace"), pos + size
        if kind == 3:
            return struct.unpack_from(">d", b, pos)[0], pos + 8
        if kind == 4:
            return bytes(b[pos : pos + size]), pos + size
        if kind in (5, 6, 9, 10):
            return int.from_bytes(b[pos : pos + size], "big"), pos + size
        if kind == 7:
            out = {}
            for _ in range(size):
                key, pos = self._decode(pos, base)
                out[key], pos = self._decode(pos, base)
            return out, pos
        if kind == 8:
            raw = b[pos : pos + size].rjust(4, b"\0")
            return struct.unpack(">i", raw)[0], pos + size
        if kind == 11:
            arr = []
            for _ in range(size):
                item, pos = self._decode(pos, base)
                arr.append(item)
            return arr, pos
        if kind == 14:
            return bool(size), pos
        if kind == 15:
            return struct.unpack_from(">f", b, pos)[0], pos + 4
        raise MmdbError(f"unsupported data type {kind}")


_OPEN_ERRORS = (OSError, MmdbError, ValueError, KeyError, IndexError, struct.error, UnicodeError)
COUNTRY_DB = "dbip-country-lite.mmdb"
ASN_DB = "dbip-asn-lite.mmdb"


def _open_reader(path: Path) -> Reader | None:
    """None when the database is missing, empty, or unreadable."""
    try:
        if not path.is_file() or path.stat().st_size < 16:
            return None
        return Reader(path)
    except _OPEN_ERRORS:
        return None


class Geo:
    """Country + ASN lookups (DB-IP Lite, bundled at build time), cached per IP. Missing databases stay unavailable."""

    def __init__(self, data_dir: Path) -> None:
        self._country = _open_reader(data_dir / COUNTRY_DB)
        self._asn = _open_reader(data_dir / ASN_DB)
        self.lookup = lru_cache(maxsize=8192)(self._lookup)

    @property
    def available(self) -> bool:
        return self._country is not None or self._asn is not None

    @staticmethod
    def _record(reader: Reader | None, packed_ip: bytes) -> dict:
        if reader is None:
            return {}
        try:
            found = reader.lookup(packed_ip)
        except _OPEN_ERRORS:
            return {}
        return found if isinstance(found, dict) else {}

    def _lookup(self, packed_ip: bytes) -> tuple[str, str, str]:
        """(iso_code, country name FR, 'Org (ASn)')"""
        code = name = org = ""
        rec = self._record(self._country, packed_ip)
        country = rec.get("country") or rec.get("registered_country") or {}
        if isinstance(country, dict):
            code = str(country.get("iso_code", "") or "")
            names = country.get("names", {})
            if isinstance(names, dict):
                name = str(names.get("fr") or names.get("en", "") or "")
        rec = self._record(self._asn, packed_ip)
        if rec.get("autonomous_system_number"):
            org = f'{rec.get("autonomous_system_organization", "")} (AS{rec["autonomous_system_number"]})'.strip()
        return code, name, org


if __name__ == "__main__":
    # Build-time self-check (the Flatpak manifest runs it): the bundled databases must answer.
    import socket
    import sys

    geo = Geo(Path(sys.argv[1]))
    for ip in ("8.8.8.8", "1.1.1.1", "2001:4860:4860::8888", "192.168.1.1"):
        fam = socket.AF_INET6 if ":" in ip else socket.AF_INET
        print(ip, geo.lookup(socket.inet_pton(fam, ip)))
    code, _, org = geo.lookup(socket.inet_aton("8.8.8.8"))
    sys.exit(0 if code == "US" and "(AS15169)" in org else 1)

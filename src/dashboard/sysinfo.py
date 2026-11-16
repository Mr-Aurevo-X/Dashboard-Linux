# Copyright (c) 2026 Mr-Aurevo-X. All rights reserved.
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

"""Static hardware info: CPU topology / caches / features (sysfs, cpuinfo), board / BIOS (dmi/id),
memory modules (udev's dmi_memory_id properties: SMBIOS type 16/17 readable without root)."""
from __future__ import annotations

import functools
import re
from collections import Counter
from pathlib import Path

from dashboard.cpu import nominal_mhz
from dashboard.readutil import read_int, read_text

_CPU_ROOT = Path("/sys/devices/system/cpu")
_UDEV_DMI = Path("/run/udev/data/+dmi:id")
_DMI_ID = Path("/sys/class/dmi/id")

_CPU_FEATURES = (
    (("pni",), "SSE3"), (("ssse3",), "SSSE3"), (("sse4_1",), "SSE4.1"), (("sse4_2",), "SSE4.2"),
    (("avx",), "AVX"), (("avx2",), "AVX2"), (("avx512f",), "AVX-512"), (("nx",), "NX"),
    (("vmx", "svm"), "Virtualisation"),
)
_PART_VENDORS = (
    ("CM", "Corsair"), ("F3-", "G.Skill"), ("F4-", "G.Skill"), ("F5-", "G.Skill"), ("KF", "Kingston"),
    ("KHX", "Kingston"), ("KVR", "Kingston"), ("BL", "Crucial"), ("CT", "Crucial"), ("HMA", "SK hynix"),
    ("HMC", "SK hynix"), ("M378", "Samsung"), ("M471", "Samsung"), ("M425", "Samsung"), ("TF", "TeamGroup"),
    ("TED", "TeamGroup"), ("PSD", "Patriot"), ("PVS", "Patriot"),
)
_RATED_SPEED = re.compile(r"(?<!\d)(1[6-9]\d{2}|[2-8]\d{3})(?!\d)")
_FORMS = {"DIMM": "DIMM", "SODIMM": "SO-DIMM", "SO-DIMM": "SO-DIMM", "FB-DIMM": "FB-DIMM", "Chip": "Soudée"}
_JUNK = {"", "unknown", "not specified", "to be filled by o.e.m.", "default string", "none", "undefined", "0000"}
_CACHE_KIND = {"Data": "d", "Instruction": "i", "Unified": ""}


def _clean(text: str | None) -> str:
    text = " ".join((text or "").split())
    return "" if text.lower() in _JUNK else text


def _fmt_kib(size: int) -> str:
    return f"{size // (1024 * 1024)} Mo" if size >= 1024 * 1024 else f"{size // 1024} Ko"


def _size_bytes(text: str) -> int:
    m = re.fullmatch(r"(\d+)([KMG]?)", text.strip())
    if not m:
        return 0
    return int(m.group(1)) * {"": 1, "K": 1024, "M": 1024**2, "G": 1024**3}[m.group(2)]


def _cpu_ids() -> list[int]:
    return sorted(int(p.name[3:]) for p in _CPU_ROOT.glob("cpu[0-9]*") if p.name[3:].isdigit() and (p / "topology").is_dir())


def _cpu_list(text: str | None) -> set[int]:
    out: set[int] = set()
    for part in (text or "").strip().split(","):
        lo, _, hi = part.partition("-")
        if lo.isdigit():
            out.update(range(int(lo), int(hi or lo) + 1))
    return out


def _kinds(ids: list[int]) -> dict[int, str]:
    """P / E per logical CPU on hybrid parts: Intel exposes cpu_core / cpu_atom PMUs, ARM uses cpu_capacity."""
    atom = _cpu_list(read_text("/sys/devices/cpu_atom/cpus"))
    if atom:
        return {i: "E" if i in atom else "P" for i in ids}
    caps = {i: read_int(_CPU_ROOT / f"cpu{i}" / "cpu_capacity") for i in ids}
    if None in caps.values() or len(set(caps.values())) < 2:
        return {i: "" for i in ids}
    top = max(v for v in caps.values() if v is not None)
    return {i: "P" if (caps[i] or 0) >= top * 0.75 else "E" for i in ids}


def topology() -> dict:
    ids = _cpu_ids()
    kinds = _kinds(ids)
    core_index: dict[tuple[int, int], int] = {}
    packages: set[int] = set()
    logical: dict[int, dict] = {}
    for i in ids:
        topo = _CPU_ROOT / f"cpu{i}" / "topology"
        pkg = read_int(topo / "physical_package_id") or 0
        core = read_int(topo / "core_id")
        key = (pkg, i if core is None else core)
        packages.add(pkg)
        core_index.setdefault(key, len(core_index))
        siblings = _cpu_list(read_text(topo / "thread_siblings_list"))
        logical[i] = {"core": core_index[key], "kind": kinds.get(i, ""), "smt": len(siblings) > 1}
    caches: Counter = Counter()
    seen: set[tuple] = set()
    for i in ids:
        for idx in sorted((_CPU_ROOT / f"cpu{i}" / "cache").glob("index*")):
            level = (read_text(idx / "level") or "").strip()
            kind = _CACHE_KIND.get((read_text(idx / "type") or "").strip(), "")
            size = _size_bytes(read_text(idx / "size") or "")
            shared = (read_text(idx / "shared_cpu_list") or "").strip()
            if not level or not size or (level, kind, shared) in seen:
                continue
            seen.add((level, kind, shared))
            caches[(int(level), kind, size)] += 1
    by_core = {v["core"]: v for v in logical.values()}
    return {
        "packages": len(packages) or 1,
        "cores": len(core_index),
        "threads": len(logical),
        "numa": len(list(Path("/sys/devices/system/node").glob("node[0-9]*"))) or 1,
        "hybrid": len({k for k in kinds.values() if k}) > 1,
        "p_cores": sum(1 for c in by_core.values() if c["kind"] == "P"),
        "e_cores": sum(1 for c in by_core.values() if c["kind"] == "E"),
        "logical": logical,
        "caches": [
            {"name": f"L{level}{kind}", "size": size, "count": n, "label": f"{n} × {_fmt_kib(size)}" if n > 1 else _fmt_kib(size)}
            for (level, kind, size), n in sorted(caches.items())
        ],
    }


def _cpuinfo() -> dict:
    info: dict[str, str] = {}
    for line in (read_text("/proc/cpuinfo") or "").splitlines():
        key, sep, value = line.partition(":")
        if not sep:
            if info:
                break
            continue
        info.setdefault(key.strip(), value.strip())
    vendor = {"GenuineIntel": "Intel", "AuthenticAMD": "AMD"}.get(info.get("vendor_id", ""), info.get("vendor_id", ""))
    ident = " ".join(
        f"{label} {info[key]}" for key, label in (("cpu family", "Family"), ("model", "Model"), ("stepping", "Stepping")) if key in info
    )
    flags = set(info.get("flags", "").split())
    return {
        "name": " ".join(info.get("model name", "Processeur").split()),
        "vendor": vendor,
        "identifier": ident,
        "features": [{"name": name, "on": any(f in flags for f in keys)} for keys, name in _CPU_FEATURES],
    }


def _udev_dmi() -> dict[str, str]:
    out: dict[str, str] = {}
    for line in (read_text(_UDEV_DMI) or "").splitlines():
        if line.startswith("E:"):
            key, _, value = line[2:].partition("=")
            out[key] = value
    return out


def _int(text: str | None) -> int:
    return int(text) if text and text.isdigit() else 0


def _module(props: dict[str, str], n: int) -> dict:
    get = lambda key: props.get(f"MEMORY_DEVICE_{n}_{key}", "")  # noqa: E731
    part = _clean(get("PART_NUMBER"))
    speed, configured = _int(get("SPEED_MTS")), _int(get("CONFIGURED_SPEED_MTS"))
    rated = max((int(m) for m in _RATED_SPEED.findall(part)), default=0)
    manufacturer = _clean(get("MANUFACTURER"))
    if not manufacturer or manufacturer.isdigit():
        manufacturer = next((name for prefix, name in _PART_VENDORS if part.upper().startswith(prefix)), "")
    millivolts = _int(get("CONFIGURED_VOLTAGE"))
    return {
        "slot": _clean(get("LOCATOR")) or _clean(get("BANK_LOCATOR")),
        "bank": _clean(get("BANK_LOCATOR")),
        "size_mb": _int(get("SIZE")) // (1024 * 1024),
        "type": _clean(get("TYPE")),
        "form": _FORMS.get(get("FORM_FACTOR"), _clean(get("FORM_FACTOR"))),
        "speed": speed,
        "configured": configured,
        "manufacturer": manufacturer,
        "part": part,
        "rated": rated if rated > max(speed, configured) else 0,
        "rank": _int(get("RANK")),
        # systemd prints this in mV on recent releases and in whole volts on older ones; the latter is useless.
        "voltage_mv": millivolts if 500 < millivolts < 5000 else 0,
        "data_width": _int(get("DATA_WIDTH")),
    }


def memory_layout() -> dict:
    props = _udev_dmi()
    count = _int(props.get("MEMORY_ARRAY_NUM_DEVICES"))
    indices = sorted({int(m.group(1)) for k in props if (m := re.match(r"MEMORY_DEVICE_(\d+)_", k))})
    modules = [_module(props, n) for n in indices]
    return {
        "slots": count or len(modules),
        "max_bytes": _int(props.get("MEMORY_ARRAY_MAX_CAPACITY")),
        "modules": modules,
    }


def _dmi(name: str) -> str:
    return _clean(read_text(_DMI_ID / name))


@functools.lru_cache(maxsize=1)
def static_info() -> dict:
    topo = topology()
    cpu = _cpuinfo()
    max_khz = read_int(_CPU_ROOT / "cpu0" / "cpufreq" / "cpuinfo_max_freq") or 0
    return {
        "cpu": {
            **cpu,
            "base_mhz": nominal_mhz(),
            "socket": "",
            "max_mhz": round(max_khz / 1000),
            "bus_mhz": 0,
            "packages": topo["packages"], "cores": topo["cores"], "threads": topo["threads"],
            "numa": topo["numa"], "hybrid": topo["hybrid"],
            "p_cores": topo["p_cores"], "e_cores": topo["e_cores"],
            "caches": topo["caches"],
            "logical": {str(k): v for k, v in topo["logical"].items()},
        },
        "board": {"manufacturer": _dmi("board_vendor"), "product": _dmi("board_name")},
        "bios": {"vendor": _dmi("bios_vendor"), "version": _dmi("bios_version"), "date": _dmi("bios_date")},
        "memory": memory_layout(),
    }

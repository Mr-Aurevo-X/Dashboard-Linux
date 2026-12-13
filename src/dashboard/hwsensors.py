# Copyright (C) 2026 Mr-Aurevo-X
# SPDX-License-Identifier: GPL-3.0-or-later
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

"""Hardware sensors from /sys/class/hwmon: temperatures, fans, voltages, power.

Exposes the same derived views as the Windows LibreHardwareMonitor wrapper (cpu / memory / gpu / fans /
temperatures / voltages) so the UI is shared. Read-only: pwm files are never written.
"""
from __future__ import annotations

import os
import re
import threading
from pathlib import Path

from dashboard.readutil import read_int, read_text

_HWMON = Path("/sys/class/hwmon")
_CPU_CHIPS = {"k10temp": "AMD Ryzen", "zenpower": "AMD Ryzen", "coretemp": "Intel Core", "cpu_thermal": "CPU"}
_GPU_CHIPS = {"amdgpu": "AMD Radeon", "nouveau": "NVIDIA (nouveau)", "i915": "Intel Graphics", "xe": "Intel Graphics"}
_MEM_CHIPS = {"spd5118": "DDR5 SPD", "jc42": "DDR4 SPD"}
_SKIP_CHIPS = {"nvme", "drivetemp"}
_BOARD_PRETTY = {
    "nct6775": "Nuvoton NCT67xx", "nct6683": "Nuvoton NCT6683", "nct6687": "Nuvoton NCT6687D", "it87": "ITE IT87xx",
    "asus_ec_sensors": "ASUS EC", "asus_wmi_sensors": "ASUS WMI", "dell_smm": "Dell SMM", "thinkpad": "ThinkPad EC",
    "gigabyte_wmi": "Gigabyte WMI", "f71882fg": "Fintek F718xx", "w83627ehf": "Winbond W83627",
    "acpitz": "Zone thermique ACPI",
}
_BOARD_VOLTAGES = {
    "+12v": 12.0, "12v": 12.0, "+5v": 5.0, "5v": 5.0, "+3.3v": 3.3, "3.3v": 3.3, "3vcc": 3.3, "avcc3": 3.3,
    "avcc": 3.3, "vsb": 3.3, "3vsb": 3.3, "cmos battery": 3.0, "vbat": 3.0, "vcore": None, "cpu vcore": None,
}
_CPU_VCORE = ("svi2_core", "vcore", "cpu vcore")
_CPU_SOC = ("svi2_soc",)
# Generic NCT6687D map (MSI boards): these labels are guesses and read ~40 °C too high on some boards.
_UNRELIABLE_TEMPS = {"nct6687": frozenset({"vrm mos", "pch", "pcie x1"})}
_TEMP_RANGE = (0.5, 125.0)
_INPUT_RE = re.compile(r"^(temp|fan|in|power)(\d+)_(input|average)$")


def _label(chip: Path, kind: str, n: int) -> str:
    text = read_text(chip / f"{kind}{n}_label")
    return " ".join(text.split()) if text else ""


def _chip_key(chip: Path, name: str) -> str:
    """Stable across reboots (hwmonN numbering is not): driver name + parent device."""
    try:
        dev = os.path.basename(os.path.realpath(chip / "device"))
    except OSError:
        dev = ""
    return f"/{name}/{dev}" if dev and dev != chip.name else f"/{name}"


def _pretty(name: str) -> str:
    if name.startswith(("r8169", "r8125", "igc", "e1000", "atlantic", "bnxt")):
        return "Carte réseau"
    if name.startswith(("iwlwifi", "mt79", "mt76", "ath1", "rtw")):
        return "Wi-Fi"
    return _CPU_CHIPS.get(name) or _GPU_CHIPS.get(name) or _MEM_CHIPS.get(name) or _BOARD_PRETTY.get(name) or name


def _group(name: str) -> str:
    if name in _CPU_CHIPS:
        return "cpu"
    if name in _GPU_CHIPS:
        return "gpu"
    if name in _MEM_CHIPS:
        return "memory"
    if name in _BOARD_PRETTY and name != "acpitz":
        return "board"
    return "other"


def _read_chip(chip: Path) -> list[dict]:
    name = (read_text(chip / "name") or "").strip()
    if not name or name in _SKIP_CHIPS:
        return []
    group = _group(name)
    key = _chip_key(chip, name)
    hw = _pretty(name)
    try:
        files = os.listdir(chip)
    except OSError:
        return []
    found: dict[tuple[str, int], str] = {}
    for f in files:
        m = _INPUT_RE.match(f)
        if m and (m.group(1) != "power" or (m.group(1), int(m.group(2))) not in found):
            found[(m.group(1), int(m.group(2)))] = f
    out: list[dict] = []
    for (kind, n), fname in sorted(found.items()):
        raw = read_int(chip / fname)
        if raw is None:
            continue
        label = _label(chip, kind, n)
        if kind == "temp":
            value = raw / 1000
            sensor_type, default = "Temperature", hw if group == "other" and n == 1 else f"{hw} #{n}"
        elif kind == "fan":
            value, sensor_type, default = float(raw), "Fan", f"Fan #{n}"
        elif kind == "in":
            value, sensor_type, default = raw / 1000, "Voltage", f"in{n}"
        else:
            value, sensor_type, default = raw / 1_000_000, "Power", f"Power #{n}"
        pwm = read_int(chip / f"pwm{n}") if kind == "fan" else None
        out.append({
            "id": f"{key}/{kind}{n}", "chip": name, "hw": hw, "group": group, "type": sensor_type,
            "name": label or default, "value": value, "labelled": bool(label),
            "pct": round(pwm * 100 / 255) if pwm is not None else None,
        })
    # Some drivers give two inputs the same label (nct6687: "Thermistor 15" twice): add the input name.
    seen: dict[tuple[str, str], int] = {}
    for s in out:
        seen[(s["type"], s["name"])] = seen.get((s["type"], s["name"]), 0) + 1
    for s in out:
        if seen[(s["type"], s["name"])] > 1:
            s["name"] = f'{s["name"]} ({s["id"].rsplit("/", 1)[-1]})'
    return out


def _pick(sensors: list[dict], names: tuple[str, ...]) -> dict | None:
    by_name = {s["name"].lower(): s for s in sensors}
    return next((by_name[n] for n in names if n in by_name), None)


def _val(sensor: dict | None) -> float | None:
    return None if sensor is None else sensor["value"]


class HardwareMonitor:
    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._sensors: list[dict] = []
        self._max: dict[str, float] = {}

    def refresh(self) -> None:
        sensors: list[dict] = []
        if _HWMON.is_dir():
            for chip in sorted(_HWMON.iterdir()):
                sensors.extend(_read_chip(chip))
        with self._lock:
            for s in sensors:
                self._max[s["id"]] = max(self._max.get(s["id"], s["value"]), s["value"])
                s["max"] = self._max[s["id"]]
            self._sensors = sensors

    def sensors(self) -> list[dict]:
        with self._lock:
            return list(self._sensors)

    def status(self) -> dict:
        sensors = self.sensors()
        if not sensors:
            return {"status": "unavailable", "error": "aucun capteur hwmon (lance « sudo sensors-detect » puis charge les modules proposés)", "hint": ""}
        hint = ""
        if not any(s["type"] == "Fan" and s["group"] == "board" for s in sensors):
            hint = (
                "Aucun contrôleur de ventilateurs carte mère n'est chargé. Lance « sudo sensors-detect » "
                "puis charge le module proposé (nct6775, it87…) pour voir les ventilateurs et tensions."
            )
        return {"status": "ready", "error": "", "hint": hint}

    # ---- derived views (same shapes as the Windows LHM wrapper) -----------------

    def cpu(self) -> dict:
        cpu = [s for s in self.sensors() if s["group"] == "cpu"]
        temps = [s for s in cpu if s["type"] == "Temperature" and _TEMP_RANGE[0] < s["value"] < _TEMP_RANGE[1]]
        volts = [s for s in cpu if s["type"] == "Voltage"]
        main = _pick(temps, ("tdie", "tctl", "package id 0", "cpu"))
        cores = sorted(
            (int(m.group(1)), s["value"]) for s in temps if (m := re.match(r"core (\d+)$", s["name"].lower()))
        )
        board = [s for s in self.sensors() if s["group"] == "board" and s["type"] == "Voltage"]
        return {
            "temp": _val(main),
            "temp_max": None if main is None else main["max"],
            "ccds": [{"name": "CCD" + s["name"][4:], "temp": s["value"]} for s in temps if s["name"].lower().startswith("tccd")],
            "cores": [{"n": i + 1, "temp": t} for i, (_core, t) in enumerate(cores)],
            "power": _val(_pick([s for s in cpu if s["type"] == "Power"], ("svi2_p_core", "package"))),
            "vcore": _val(_pick(volts, _CPU_VCORE) or _pick(board, _CPU_VCORE)),
            "soc": _val(_pick(volts, _CPU_SOC)),
        }

    def memory(self) -> dict:
        mem = [s for s in self.sensors() if s["group"] == "memory" and s["type"] == "Temperature"]
        return {"dimms": len({s["id"].rsplit("/", 1)[0] for s in mem}), "temps": [{"hw": s["hw"], "temp": s["value"]} for s in mem]}

    def gpu(self) -> dict:
        gpu = [s for s in self.sensors() if s["group"] == "gpu"]
        temps = [s for s in gpu if s["type"] == "Temperature"]
        return {
            "hotspot": _val(_pick(temps, ("junction",))),
            "mem_junction": _val(_pick(temps, ("mem",))),
            "voltage": _val(_pick([s for s in gpu if s["type"] == "Voltage"], ("vddgfx",))),
            "power": _val(next((s for s in gpu if s["type"] == "Power"), None)),
            "fan_rpm": [s["value"] for s in gpu if s["type"] == "Fan"],
            "pcie_rx": None,
            "pcie_tx": None,
        }

    def fans(self) -> list[dict]:
        return [
            {"id": s["id"], "name": s["name"], "hw": s["hw"], "group": s["group"], "rpm": s["value"], "max_rpm": s["max"], "pct": s["pct"]}
            for s in self.sensors()
            if s["type"] == "Fan"
        ]

    def temperatures(self) -> list[dict]:
        return [
            {
                "id": s["id"], "name": s["name"], "hw": s["hw"], "group": s["group"], "value": s["value"],
                "min": None, "max": s["max"], "unreliable": s["name"].lower() in _UNRELIABLE_TEMPS.get(s["chip"], ()),
            }
            for s in self.sensors()
            if s["type"] == "Temperature" and _TEMP_RANGE[0] < s["value"] < _TEMP_RANGE[1]
        ]

    def voltages(self) -> list[dict]:
        out = []
        for s in self.sensors():
            if s["type"] != "Voltage" or not s["labelled"]:
                continue
            key = s["name"].lower()
            if s["group"] == "board" and key in _BOARD_VOLTAGES:
                out.append({"id": s["id"], "name": s["name"], "group": "board", "value": s["value"], "nominal": _BOARD_VOLTAGES[key]})
            elif s["group"] == "cpu" and key in _CPU_VCORE + _CPU_SOC:
                out.append({"id": s["id"], "name": "CPU " + s["name"].split("_")[-1].title(), "group": "cpu", "value": s["value"], "nominal": None})
            elif s["group"] == "gpu" and key == "vddgfx":
                out.append({"id": s["id"], "name": "GPU Core", "group": "gpu", "value": s["value"], "nominal": None})
        return out

# Copyright (c) 2026 Mr-Aurevo-X. All rights reserved.
# SPDX-License-Identifier: PolyForm-Noncommercial-1.0.0
# Author: Mr-Aurevo-X | https://github.com/Mr-Aurevo-X

"""Battery status from /sys/class/power_supply. Returns None on a desktop."""
from __future__ import annotations

from pathlib import Path

from dashboard.readutil import read_int, read_text

_ROOT = Path("/sys/class/power_supply")
_CHEMISTRY = {"li-ion": "Li-Ion", "li-poly": "Li-Po", "nimh": "NiMH", "nicd": "NiCd", "lifepo": "LiFePO4"}


def _text(path: Path) -> str:
    return (read_text(path) or "").strip()


def _system_battery() -> Path | None:
    """Laptop pack only: peripherals (mouse, gamepad) report scope=Device."""
    if not _ROOT.is_dir():
        return None
    for dev in sorted(_ROOT.iterdir()):
        if _text(dev / "type") == "Battery" and _text(dev / "scope") != "Device" and _text(dev / "present") != "0":
            return dev
    return None


def _on_ac() -> bool:
    return any(_text(d / "type") == "Mains" and _text(d / "online") == "1" for d in _ROOT.iterdir())


def sample() -> dict | None:
    dev = _system_battery()
    if dev is None:
        return None
    volt_uv = read_int(dev / "voltage_now")
    design_uv = read_int(dev / "voltage_min_design") or volt_uv

    def energy_mwh(name: str) -> int:
        uwh = read_int(dev / f"energy_{name}")
        if uwh is not None:
            return round(uwh / 1000)
        uah = read_int(dev / f"charge_{name}")
        return round(uah * design_uv / 1e9) if uah is not None and design_uv else 0

    now, full, design = energy_mwh("now"), energy_mwh("full"), energy_mwh("full_design")
    power_uw = read_int(dev / "power_now")
    if power_uw is None:
        current_ua = read_int(dev / "current_now")
        power_uw = round(current_ua * volt_uv / 1e6) if current_ua is not None and volt_uv else 0
    status = _text(dev / "status").lower()
    state = {"charging": "charging", "discharging": "discharging"}.get(status, "ac" if _on_ac() else "idle")
    rate_mw = round(abs(power_uw) / 1000) * (-1 if state == "discharging" else 1)
    capacity = read_int(dev / "capacity")
    battery = {
        "state": state,
        "percent": capacity if capacity is not None else (round(now / full * 100) if full else None),
        "capacity_mwh": now,
        "full_mwh": full,
        "design_mwh": design,
        "health": round(full / design * 100) if design and full else None,
        "rate_mw": rate_mw,
        "voltage_mv": round(volt_uv / 1000) if volt_uv else 0,
        "cycles": read_int(dev / "cycle_count") or None,
        "chemistry": _CHEMISTRY.get(_text(dev / "technology").lower(), _text(dev / "technology")),
    }
    if state == "discharging" and rate_mw:
        battery["remaining_s"] = round(now / abs(rate_mw) * 3600)
    elif state == "charging" and rate_mw and full > now:
        battery["remaining_s"] = round((full - now) / rate_mw * 3600)
    return battery

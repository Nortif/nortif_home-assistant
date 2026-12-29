"""Presets of a Drive: labels, lookup by name, and the preset the antenna is at."""

from __future__ import annotations

from typing import Any

from .commands import axis_channels
from .coordinator import DriveData
from .shaper import azimuth_diff

# A command that did not reach its end does not make its preset the current one.
FAILED_STATUSES = {"rejected", "failed", "expired", "device_offline"}


def preset_labels(drive: DriveData) -> dict[str, str]:
    """Label of every preset by ID: its name, numbered when two presets share it."""
    labels: dict[str, str] = {}
    seen: dict[str, int] = {}
    for preset in drive.presets():
        name = str(preset.get("name") or preset["id"])
        seen[name] = seen.get(name, 0) + 1
        labels[str(preset["id"])] = name if seen[name] == 1 else f"{name} ({seen[name]})"
    return labels


def find_preset(drive: DriveData, wanted: str) -> str | None:
    """ID of the preset with this ID, label or name (case ignored)."""
    labels = preset_labels(drive)
    if wanted in labels:
        return wanted
    folded = wanted.strip().casefold()
    return next((pid for pid, label in labels.items() if label.casefold() == folded), None)


def current_preset(drive: DriveData) -> str | None:
    """The preset the antenna is at: every target reached with the rotators idle, or the follow preset last sent."""
    command = drive.last_command or {}
    if command.get("name") == "goto_preset" and command.get("status") not in FAILED_STATUSES:
        sent = (command.get("args") or {}).get("preset")
        preset = next((p for p in drive.presets() if p["id"] == sent), None)
        if preset is not None and preset.get("follow"):
            return str(sent)
    azimuth_ch = axis_channels(drive).get("az")
    for preset in drive.presets():
        targets = preset.get("targets")
        if not isinstance(targets, list) or not targets:
            continue
        if all(_at_target(drive, t, azimuth_ch) for t in targets):
            return str(preset["id"])
    return None


def _at_target(drive: DriveData, target: Any, azimuth_ch: int | None) -> bool:
    if not isinstance(target, dict) or not isinstance(target.get("deg"), int | float):
        return False
    state = drive.rotator_state(target.get("ch"))
    position = (state or {}).get("position_deg")
    if not isinstance(position, int | float) or (state or {}).get("state") != "idle":
        return False
    rotator = next((r for r in drive.rotators() if r.get("ch") == target["ch"]), {})
    band = max(1.0, float(rotator.get("dead_band_deg") or 0))
    diff = azimuth_diff(position, target["deg"]) if target["ch"] == azimuth_ch else abs(position - target["deg"])
    return diff <= band

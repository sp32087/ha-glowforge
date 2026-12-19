"""Helpers for turning raw Glowforge machine payloads into HA-friendly data."""
from __future__ import annotations

from typing import Any

from .const import (
    ACTIVITY_TYPE_MAP,
    CONDITION_STATUS_MAP,
    FAULT_CONDITIONS,
    PRINT_STATUS_MAP,
    STATUS_BUSY,
    STATUS_CONNECTING,
    STATUS_FAULT,
    STATUS_LID_OPEN,
    STATUS_OFFLINE,
    STATUS_READY,
    STATUS_UNKNOWN,
)


def compute_status(machine: dict[str, Any]) -> str:
    """Collapse a machine payload into one of a small set of status slugs."""
    state = machine.get("state")
    conditions = machine.get("conditions") or []
    activity = machine.get("activity")

    if state == "unavailable":
        return STATUS_CONNECTING if "connecting" in conditions else STATUS_OFFLINE

    if "lid_open" in conditions:
        return STATUS_LID_OPEN

    if any(c in FAULT_CONDITIONS for c in conditions):
        return STATUS_FAULT

    if activity:
        atype = activity.get("type")
        astatus = activity.get("status") or activity.get("state")
        if atype == "print" and astatus:
            return PRINT_STATUS_MAP.get(astatus, astatus)
        if atype in ACTIVITY_TYPE_MAP:
            return ACTIVITY_TYPE_MAP[atype]
        return atype or STATUS_BUSY

    # No active print/activity, but the machine is doing routine upkeep
    # (recentering, rescanning, reconnecting, updating) that's worth
    # surfacing rather than just showing "busy".
    for condition in conditions:
        if condition in CONDITION_STATUS_MAP:
            return CONDITION_STATUS_MAP[condition]

    if state == "ready":
        return STATUS_READY
    if state == "active":
        return STATUS_BUSY
    return state or STATUS_UNKNOWN


def current_print_progress(machine: dict[str, Any]) -> float | None:
    """Return 0-100 percent complete for an in-progress print, if known."""
    activity = machine.get("activity") or {}
    if activity.get("type") != "print":
        return None
    duration = activity.get("duration")
    remaining = activity.get("time_remaining")
    if not duration:
        return None
    if remaining is None:
        return None
    elapsed = max(duration - remaining, 0)
    return round(min(elapsed / duration, 1.0) * 100, 1)


def current_print_id(machine: dict[str, Any]) -> int | str | None:
    """Return the print job id if a print is the active activity."""
    activity = machine.get("activity") or {}
    if activity.get("type") == "print":
        return activity.get("id")
    return None


def current_material_code(machine: dict[str, Any]) -> str | None:
    """Return the material code of the active print, or the detected material."""
    activity = machine.get("activity") or {}
    if activity.get("type") == "print" and activity.get("material_code"):
        return activity["material_code"]
    material = machine.get("material") or {}
    materials = material.get("materials") or []
    if materials:
        return materials[0].get("code") or materials[0].get("name")
    return None

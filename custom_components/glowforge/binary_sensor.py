"""Binary sensors for the Glowforge integration."""
from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .const import CONDITION_LABELS, FAULT_CONDITIONS
from .entity import GlowforgeEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    entities: list[GlowforgeEntity] = []
    for coordinator in entry.runtime_data.coordinators.values():
        entities.extend(
            [
                GlowforgeOnlineSensor(coordinator),
                GlowforgeLidOpenSensor(coordinator),
                GlowforgeWaitingForButtonSensor(coordinator),
                GlowforgePrintingSensor(coordinator),
                GlowforgeProblemSensor(coordinator),
            ]
        )
    async_add_entities(entities)


class GlowforgeOnlineSensor(GlowforgeEntity, BinarySensorEntity):
    """Whether the machine is reachable/online."""

    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_translation_key = "online"

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "online")

    @property
    def is_on(self) -> bool:
        return self.machine.get("state") != "unavailable"


class GlowforgeLidOpenSensor(GlowforgeEntity, BinarySensorEntity):
    """Whether the lid is currently open."""

    _attr_device_class = BinarySensorDeviceClass.OPENING
    _attr_translation_key = "lid_open"

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "lid_open")

    @property
    def is_on(self) -> bool:
        return "lid_open" in (self.machine.get("conditions") or [])


class GlowforgeWaitingForButtonSensor(GlowforgeEntity, BinarySensorEntity):
    """On while the machine is parked waiting for the physical print button.

    Glowforge requires a physical button press on the machine before it will
    actually fire the laser - there is no known API call that substitutes for
    it (it never shows up as a network request in the web app either). This
    sensor turns on right when that button press is needed, so it can be used
    to trigger an external "button pusher" automation if you have one.
    """

    _attr_translation_key = "waiting_for_button"
    _attr_icon = "mdi:gesture-tap-button"

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "waiting_for_button")

    @property
    def is_on(self) -> bool:
        activity = self.machine.get("activity") or {}
        return activity.get("type") == "print" and activity.get("status") == "waiting"


class GlowforgePrintingSensor(GlowforgeEntity, BinarySensorEntity):
    """On for the entire life of a print job - from creation until it is
    fully finished, cancelled, or failed.

    This is the entity to trigger automations off of: it turns on the
    moment a job is submitted (before autofocus even starts) and only turns
    off once the machine has no print activity left at all - i.e. after
    cooldown, once it's genuinely done, not just once the laser stops
    moving. That makes the on->off transition a reliable "job finished"
    trigger (for a completion notification) and the off->on transition a
    reliable "job started" trigger. The `status`/`title`/`started_by`
    attributes keep the *last known* values for a beat after turning off, so
    a notification automation can still read what just finished/who ran it.

    The `did_run` attribute is true once the job actually reached the
    `printing` status at least once. Use it to tell "ran to completion (or
    was stopped mid-print)" apart from "cancelled before it ever started
    cutting" - both end up as the same final `cancelled` status, so that's
    the only way to distinguish them. It resets per job.
    """

    _attr_translation_key = "printing"
    _attr_icon = "mdi:printer-3d-nozzle"

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "printing")
        self._last_activity: dict[str, Any] = self._current_print_activity()
        self._last_job_id: Any = self._last_activity.get("id")
        self._did_run: bool = self._last_activity.get("status") == "printing"

    def _current_print_activity(self) -> dict[str, Any]:
        activity = self.machine.get("activity") or {}
        return activity if activity.get("type") == "print" else {}

    @callback
    def _handle_coordinator_update(self) -> None:
        activity = self._current_print_activity()
        if activity:
            job_id = activity.get("id")
            if job_id != self._last_job_id:
                self._last_job_id = job_id
                self._did_run = False
            if activity.get("status") == "printing":
                self._did_run = True
            self._last_activity = activity
        super()._handle_coordinator_update()

    @property
    def is_on(self) -> bool:
        return bool(self._current_print_activity())

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {
            "title": self._last_activity.get("title"),
            "status": self._last_activity.get("status"),
            "started_by": self._last_activity.get("username"),
            "did_run": self._did_run,
        }


class GlowforgeProblemSensor(GlowforgeEntity, BinarySensorEntity):
    """On when the machine reports an actual fault.

    Only trips for real alerts (fan faults, overheating, coolant, the rear
    interlock, an accelerometer-detected obstacle, a beam fault). Conditions
    like head_lost/focus_lost/bed_changed are the machine routinely
    recentering/rescanning itself, not faults, so they don't set this - they
    show up in the status sensor instead (as "centering"/"focusing"/etc).
    """

    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_translation_key = "problem"

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "problem")

    @property
    def _faults(self) -> list[str]:
        conditions = self.machine.get("conditions") or []
        return [c for c in conditions if c in FAULT_CONDITIONS]

    @property
    def is_on(self) -> bool:
        return bool(self._faults)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        faults = self._faults
        return {
            "conditions": faults,
            "condition_labels": [CONDITION_LABELS.get(c, c) for c in faults],
        }

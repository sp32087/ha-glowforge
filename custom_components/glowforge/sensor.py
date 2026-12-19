"""Sensors for the Glowforge integration."""
from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any

from homeassistant.components.sensor import SensorDeviceClass, SensorEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import UnitOfTime
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import CONDITION_LABELS, STATUS_OPTIONS
from .entity import GlowforgeEntity
from .helpers import compute_status, current_material_code, current_print_progress


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    entities: list[GlowforgeEntity] = []
    for coordinator in entry.runtime_data.coordinators.values():
        entities.extend(
            [
                GlowforgeStatusSensor(coordinator),
                GlowforgeJobTitleSensor(coordinator),
                GlowforgeProgressSensor(coordinator),
                GlowforgeTimeRemainingSensor(coordinator),
                GlowforgeFinishTimeSensor(coordinator),
                GlowforgeMaterialSensor(coordinator),
                GlowforgeOperatorSensor(coordinator),
            ]
        )
    async_add_entities(entities)

    # One sensor per user with access to each machine. Users can be added
    # later, so new emails are picked up whenever the coordinator refreshes.
    for coordinator in entry.runtime_data.coordinators.values():
        known: set[str] = set()

        @callback
        def _add_new_users(coordinator=coordinator, known=known) -> None:
            new = [
                GlowforgeUserSensor(coordinator, email)
                for user in coordinator.users
                if (email := (user.get("email") or "").lower()) and email not in known
            ]
            known.update(entity.email for entity in new)
            if new:
                async_add_entities(new)

        _add_new_users()
        entry.async_on_unload(coordinator.async_add_listener(_add_new_users))


class GlowforgeStatusSensor(GlowforgeEntity, SensorEntity):
    """Overall machine status (ready, centering, scanning, running, ...)."""

    _attr_translation_key = "status"
    _attr_icon = "mdi:printer-3d"
    _attr_device_class = SensorDeviceClass.ENUM
    _attr_options = STATUS_OPTIONS

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "status")

    @property
    def native_value(self) -> str:
        return compute_status(self.machine)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        machine = self.machine
        activity = machine.get("activity") or {}
        conditions = machine.get("conditions") or []
        return {
            "raw_state": machine.get("state"),
            "conditions": conditions,
            "condition_labels": [CONDITION_LABELS.get(c, c) for c in conditions],
            "activity_type": activity.get("type"),
            "activity_status": activity.get("status") or activity.get("state"),
            "model": machine.get("model"),
            "tube_type": machine.get("tube_type"),
            "air_filter": machine.get("air_filter"),
        }


class GlowforgeJobTitleSensor(GlowforgeEntity, SensorEntity):
    """Name of the design currently printing, if any."""

    _attr_translation_key = "current_job"
    _attr_icon = "mdi:file-document-outline"

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "current_job")

    @property
    def native_value(self) -> str | None:
        activity = self.machine.get("activity") or {}
        if activity.get("type") != "print":
            return None
        return activity.get("title")


class GlowforgeProgressSensor(GlowforgeEntity, SensorEntity):
    """Percent complete of the active print."""

    _attr_translation_key = "progress"
    _attr_native_unit_of_measurement = "%"
    _attr_icon = "mdi:progress-clock"

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "progress")

    @property
    def native_value(self) -> float | None:
        return current_print_progress(self.machine)


class GlowforgeTimeRemainingSensor(GlowforgeEntity, SensorEntity):
    """Seconds remaining in the active print."""

    _attr_translation_key = "time_remaining"
    _attr_device_class = SensorDeviceClass.DURATION
    _attr_native_unit_of_measurement = UnitOfTime.SECONDS
    _attr_icon = "mdi:timer-sand"

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "time_remaining")

    @property
    def native_value(self) -> float | None:
        activity = self.machine.get("activity") or {}
        if activity.get("type") != "print":
            return None
        remaining = activity.get("time_remaining")
        return round(remaining) if remaining is not None else None


class GlowforgeFinishTimeSensor(GlowforgeEntity, SensorEntity):
    """Estimated wall-clock time the current print will finish."""

    _attr_translation_key = "estimated_finish"
    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_icon = "mdi:calendar-clock"

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "estimated_finish")

    @property
    def native_value(self) -> datetime | None:
        activity = self.machine.get("activity") or {}
        if activity.get("type") != "print":
            return None
        remaining = activity.get("time_remaining")
        if remaining is None:
            return None
        return datetime.now(timezone.utc) + timedelta(seconds=remaining)


class GlowforgeMaterialSensor(GlowforgeEntity, SensorEntity):
    """Material of the current print (or the detected material).

    The machine only reports a code like "Glowforge:21"; it's resolved to a
    readable name (e.g. 'Corrugated Cardboard, 1/8"') via the Proofgrade
    catalog. Codes missing from the catalog are shown as-is.
    """

    _attr_translation_key = "material"
    _attr_icon = "mdi:layers-outline"

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "material")

    def _catalog_entry(self) -> dict[str, Any]:
        code = current_material_code(self.machine)
        return self.coordinator.materials.get(code, {}) if code else {}

    @property
    def native_value(self) -> str | None:
        return self._catalog_entry().get("title") or current_material_code(self.machine)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        entry = self._catalog_entry()
        variety = entry.get("variety") or {}
        thumbnails = variety.get("thumbnails") or []
        thumbnail = thumbnails[0] if thumbnails else None
        if thumbnail and thumbnail.startswith("//"):
            thumbnail = f"https:{thumbnail}"
        return {
            "material_code": current_material_code(self.machine),
            "material_type": variety.get("type_name"),
            "thickness": entry.get("thickness_name"),
            "nominal_thickness_mm": entry.get("nominal_thickness"),
            "thumbnail": thumbnail,
        }


class GlowforgeOperatorSensor(GlowforgeEntity, SensorEntity):
    """Who started the current print.

    Multiple Glowforge accounts can have access to the same machine (owner +
    invited/premium "additional users"). The machine status endpoint doesn't
    say who's *logged in*, but every print job it reports carries the email
    of whoever submitted it - this surfaces that.
    """

    _attr_translation_key = "started_by"
    _attr_icon = "mdi:account"

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "started_by")

    @property
    def native_value(self) -> str | None:
        activity = self.machine.get("activity") or {}
        if activity.get("type") != "print":
            return None
        return activity.get("username")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        activity = self.machine.get("activity") or {}
        email = activity.get("username") if activity.get("type") == "print" else None
        return {
            "user_id": activity.get("user_id"),
            **user_attributes(self.coordinator.user_by_email(email)),
        }


def user_attributes(user: dict[str, Any]) -> dict[str, Any]:
    """Attributes describing one machine user from the users list."""
    return {
        "name": user.get("name"),
        "roles": user.get("roles") or [],
        "owner": "owner" in (user.get("roles") or []),
        "added_at": user.get("added_at"),
        "last_print_at": user.get("last_print_at"),
    }


class GlowforgeUserSensor(GlowforgeEntity, SensorEntity):
    """One user with access to the machine, identified by email.

    The state is when they last printed on this machine; everything else
    the users list reports (name, roles, when they were added) is exposed
    as attributes.
    """

    _attr_device_class = SensorDeviceClass.TIMESTAMP
    _attr_icon = "mdi:account"

    def __init__(self, coordinator, email: str) -> None:
        super().__init__(coordinator, f"user_{email}")
        self.email = email
        self._attr_name = email

    @property
    def _user(self) -> dict[str, Any]:
        return self.coordinator.user_by_email(self.email)

    @property
    def available(self) -> bool:
        return super().available and bool(self._user)

    @property
    def native_value(self) -> datetime | None:
        last_print = self._user.get("last_print_at")
        return dt_util.parse_datetime(last_print) if last_print else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        return {"email": self.email, **user_attributes(self._user)}

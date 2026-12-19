"""Base entity for Glowforge machines."""
from __future__ import annotations

from typing import Any

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import GlowforgeMachineCoordinator


class GlowforgeEntity(CoordinatorEntity[GlowforgeMachineCoordinator]):
    """Common base for all entities tied to one machine."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: GlowforgeMachineCoordinator, key: str) -> None:
        super().__init__(coordinator)
        self._key = key
        self._attr_unique_id = f"{coordinator.serial}_{key}"
        machine = coordinator.data or {}
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, coordinator.serial)},
            name=machine.get("display_name") or coordinator.serial,
            manufacturer="Glowforge",
            model=machine.get("model"),
            serial_number=coordinator.serial,
        )

    @property
    def machine(self) -> dict[str, Any]:
        """Return the latest raw machine payload."""
        return self.coordinator.data or {}

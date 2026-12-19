"""Switch platform for the Glowforge integration."""
from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .api import GlowforgeError
from .entity import GlowforgeEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    entities = [
        GlowforgeAirFilterSwitch(coordinator)
        for coordinator in entry.runtime_data.coordinators.values()
    ]
    async_add_entities(entities)


class GlowforgeAirFilterSwitch(GlowforgeEntity, SwitchEntity):
    """The "External air filter" setting from the web app's machine settings.

    Attached is signalled by the machine payload carrying `air_filter`
    (e.g. "aff"); when detached the key is omitted entirely. Only accounts
    with the `assign_air_filter` ability can change it.
    """

    _attr_translation_key = "air_filter"
    _attr_icon = "mdi:air-filter"
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "air_filter")

    @property
    def available(self) -> bool:
        return super().available and "assign_air_filter" in (
            self.machine.get("abilities") or []
        )

    @property
    def is_on(self) -> bool:
        return bool(self.machine.get("air_filter"))

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._async_set(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._async_set(False)

    async def _async_set(self, attached: bool) -> None:
        try:
            await self.coordinator.client.async_set_air_filter(
                self.coordinator.serial, attached
            )
        except GlowforgeError as err:
            raise HomeAssistantError(f"Could not update air filter: {err}") from err
        await self.coordinator.async_request_refresh()

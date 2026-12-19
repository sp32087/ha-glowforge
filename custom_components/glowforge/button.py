"""Button platform for the Glowforge integration."""
from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .api import GlowforgeError
from .entity import GlowforgeEntity
from .helpers import current_print_id


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    entities = [
        GlowforgeCancelButton(coordinator)
        for coordinator in entry.runtime_data.coordinators.values()
    ]
    async_add_entities(entities)


class GlowforgeCancelButton(GlowforgeEntity, ButtonEntity):
    """Cancels the currently queued or running print.

    This is the only remote action Glowforge's API exposes for a print job -
    there is no "start" counterpart, so it can't be used to trigger a print
    that's waiting on the physical button.
    """

    _attr_translation_key = "cancel_print"
    _attr_icon = "mdi:cancel"

    def __init__(self, coordinator) -> None:
        super().__init__(coordinator, "cancel_print")

    @property
    def available(self) -> bool:
        return super().available and current_print_id(self.machine) is not None

    async def async_press(self) -> None:
        print_id = current_print_id(self.machine)
        if print_id is None:
            raise HomeAssistantError("No active print to cancel")
        try:
            await self.coordinator.client.async_cancel_print(print_id)
        except GlowforgeError as err:
            raise HomeAssistantError(f"Could not cancel print: {err}") from err
        await self.coordinator.async_request_refresh()

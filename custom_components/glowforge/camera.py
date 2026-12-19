"""Camera platform for the Glowforge integration.

The machine's lid camera is a still image, refreshed by the machine itself
whenever it takes a new scan (autofocus, print start/finish, etc.) - not a
live feed, and not something we found a way to trigger on demand. This
entity simply surfaces the latest available shot.
"""
from __future__ import annotations

import asyncio
import logging

import aiohttp
from homeassistant.components.camera import Camera
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .entity import GlowforgeEntity

_LOGGER = logging.getLogger(__name__)
_FETCH_TIMEOUT = aiohttp.ClientTimeout(total=10)
_RETRY_ATTEMPTS = 2


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    entities = [
        GlowforgeLidCamera(hass, coordinator)
        for coordinator in entry.runtime_data.coordinators.values()
    ]
    async_add_entities(entities)


class GlowforgeLidCamera(GlowforgeEntity, Camera):
    """Latest bed/lid photo taken by the machine."""

    _attr_translation_key = "lid_camera"

    def __init__(self, hass: HomeAssistant, coordinator) -> None:
        GlowforgeEntity.__init__(self, coordinator, "lid_camera")
        Camera.__init__(self)
        self._hass = hass

    @property
    def available(self) -> bool:
        return bool(self.machine.get("lid_image"))

    async def async_camera_image(
        self, width: int | None = None, height: int | None = None
    ) -> bytes | None:
        session: aiohttp.ClientSession = async_get_clientsession(self._hass)
        last_error: str | None = None

        for attempt in range(1, _RETRY_ATTEMPTS + 1):
            # Re-read the URL fresh each attempt in case the coordinator
            # polled again in between (the signed URL is re-issued on every
            # machine status response, so a mid-retry refresh only helps).
            url = self.machine.get("lid_image")
            if not url:
                _LOGGER.debug("No lid_image URL available yet for %s", self.coordinator.serial)
                return None
            try:
                async with session.get(url, timeout=_FETCH_TIMEOUT) as resp:
                    if resp.status == 200:
                        return await resp.read()
                    last_error = f"HTTP {resp.status}"
            except (aiohttp.ClientError, asyncio.TimeoutError) as err:
                last_error = str(err)

            if attempt < _RETRY_ATTEMPTS:
                await asyncio.sleep(0.5)

        _LOGGER.warning(
            "Could not fetch Glowforge lid image for %s after %d attempt(s): %s",
            self.coordinator.serial,
            _RETRY_ATTEMPTS,
            last_error,
        )
        return None

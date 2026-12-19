"""The Glowforge integration."""
from __future__ import annotations

import logging
from dataclasses import dataclass

import aiohttp
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD, Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed, ConfigEntryNotReady

from .api import GlowforgeAuthError, GlowforgeClient, GlowforgeError
from .const import (
    CONF_ACTIVE_SCAN_INTERVAL,
    CONF_SCAN_INTERVAL,
    DEFAULT_ACTIVE_SCAN_INTERVAL,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
)
from .coordinator import GlowforgeMachineCoordinator

_LOGGER = logging.getLogger(__name__)

PLATFORMS: list[Platform] = [
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
    Platform.CAMERA,
    Platform.BUTTON,
    Platform.SWITCH,
]


@dataclass
class GlowforgeRuntimeData:
    """Runtime data stored on the config entry."""

    session: aiohttp.ClientSession
    client: GlowforgeClient
    coordinators: dict[str, GlowforgeMachineCoordinator]


GlowforgeConfigEntry = ConfigEntry[GlowforgeRuntimeData]


async def async_setup_entry(hass: HomeAssistant, entry: GlowforgeConfigEntry) -> bool:
    """Set up Glowforge from a config entry."""
    email = entry.data[CONF_EMAIL]
    password = entry.data[CONF_PASSWORD]
    idle_interval = entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
    active_interval = entry.options.get(
        CONF_ACTIVE_SCAN_INTERVAL, DEFAULT_ACTIVE_SCAN_INTERVAL
    )

    # A dedicated session with a real cookie jar is required: the shared HA
    # session uses a DummyCookieJar, but the Glowforge login flow depends on
    # session cookies carrying over between requests.
    session = aiohttp.ClientSession()
    client = GlowforgeClient(session, email, password)

    try:
        await client.async_login()
        machines = await client.async_get_machines()
    except GlowforgeAuthError as err:
        await session.close()
        raise ConfigEntryAuthFailed(str(err)) from err
    except GlowforgeError as err:
        await session.close()
        raise ConfigEntryNotReady(str(err)) from err

    serials: list[str] = entry.data.get("serials") or [m["serial"] for m in machines]

    coordinators: dict[str, GlowforgeMachineCoordinator] = {}
    for serial in serials:
        coordinator = GlowforgeMachineCoordinator(
            hass, client, serial, idle_interval, active_interval
        )
        await coordinator.async_config_entry_first_refresh()
        coordinators[serial] = coordinator

    entry.runtime_data = GlowforgeRuntimeData(
        session=session, client=client, coordinators=coordinators
    )

    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    return True


async def _async_update_listener(hass: HomeAssistant, entry: GlowforgeConfigEntry) -> None:
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: GlowforgeConfigEntry) -> bool:
    """Unload a config entry."""
    unload_ok = await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
    if unload_ok:
        await entry.runtime_data.session.close()
    return unload_ok

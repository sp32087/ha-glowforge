"""Data update coordinator for a single Glowforge machine."""
from __future__ import annotations

import logging
import time
from datetime import timedelta
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import GlowforgeClient, GlowforgeError
from .const import DOMAIN
from .helpers import current_material_code

_LOGGER = logging.getLogger(__name__)

# How often an unknown material code may trigger a catalog re-fetch.
MATERIAL_CATALOG_RETRY = 3600
# How often the list of users with access to the machine is refreshed.
USERS_REFRESH = 3600


class GlowforgeMachineCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Polls a single machine's status endpoint.

    Polls at `active_interval` whenever the machine reports any activity at
    all (autofocusing/waiting-for-button/printing/centering/scanning/etc.),
    and backs off to the much gentler `idle_interval` the rest of the time
    (which is most of the time). This keeps things like the time-remaining
    countdown and the waiting-for-button signal reasonably fresh exactly
    when it matters, without polling Glowforge's servers hard around the
    clock.
    """

    def __init__(
        self,
        hass: HomeAssistant,
        client: GlowforgeClient,
        serial: str,
        idle_interval: int,
        active_interval: int,
    ) -> None:
        self._idle_interval = timedelta(seconds=idle_interval)
        self._active_interval = timedelta(seconds=active_interval)
        super().__init__(
            hass,
            _LOGGER,
            name=f"{DOMAIN}-{serial}",
            update_interval=self._idle_interval,
        )
        self.client = client
        self.serial = serial
        self.materials: dict[str, dict[str, Any]] = {}
        self._materials_fetched: float | None = None
        self.users: list[dict[str, Any]] = []
        self._users_fetched: float | None = None
        self._had_activity = False

    async def _async_update_data(self) -> dict[str, Any]:
        try:
            data = await self.client.async_get_machine(self.serial)
        except GlowforgeError as err:
            raise UpdateFailed(str(err)) from err

        self.update_interval = (
            self._active_interval if data.get("activity") else self._idle_interval
        )
        await self._async_ensure_material(data)
        await self._async_refresh_users(data)
        return data

    async def _async_refresh_users(self, data: dict[str, Any]) -> None:
        """Refresh the machine's user list hourly, and whenever a job ends.

        The job-end refresh keeps each user's last_print_at current without
        polling the list alongside every status update.
        """
        has_activity = bool(data.get("activity"))
        job_ended = self._had_activity and not has_activity
        self._had_activity = has_activity
        if (
            not job_ended
            and self._users_fetched is not None
            and time.monotonic() - self._users_fetched < USERS_REFRESH
        ):
            return
        self._users_fetched = time.monotonic()
        try:
            users_by_serial = await self.client.async_get_machine_users()
        except GlowforgeError as err:
            _LOGGER.warning("Could not fetch Glowforge machine users: %s", err)
            return
        self.users = users_by_serial.get(self.serial, [])

    def user_by_email(self, email: str | None) -> dict[str, Any]:
        """Return the user entry matching `email` (case-insensitive), if any."""
        if not email:
            return {}
        email = email.lower()
        return next(
            (u for u in self.users if (u.get("email") or "").lower() == email), {}
        )

    async def _async_ensure_material(self, data: dict[str, Any]) -> None:
        """Load the material catalog lazily, when a code it lacks shows up.

        This covers the first print, Proofgrade materials added after the
        catalog was fetched, and a previous fetch having failed - while
        never hitting the (~270 KB) catalog more than once an hour.
        """
        code = current_material_code(data)
        if not code or code in self.materials:
            return
        if (
            self._materials_fetched is not None
            and time.monotonic() - self._materials_fetched < MATERIAL_CATALOG_RETRY
        ):
            return
        self._materials_fetched = time.monotonic()
        try:
            catalog = await self.client.async_get_materials(data.get("tube_type"))
        except GlowforgeError as err:
            _LOGGER.warning("Could not fetch Glowforge material catalog: %s", err)
            return
        self.materials = {m["id"]: m for m in catalog if m.get("id")}

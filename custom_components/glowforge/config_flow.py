"""Config flow for the Glowforge integration."""
from __future__ import annotations

import logging
from typing import Any

import aiohttp
import voluptuous as vol
from homeassistant.config_entries import ConfigFlow, ConfigFlowResult, OptionsFlow
from homeassistant.const import CONF_EMAIL, CONF_PASSWORD
from homeassistant.core import callback

from .api import GlowforgeAuthError, GlowforgeClient, GlowforgeError
from .const import (
    CONF_ACTIVE_SCAN_INTERVAL,
    CONF_SCAN_INTERVAL,
    DEFAULT_ACTIVE_SCAN_INTERVAL,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
)

_LOGGER = logging.getLogger(__name__)

STEP_USER_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_EMAIL): str,
        vol.Required(CONF_PASSWORD): str,
    }
)


class GlowforgeConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for Glowforge."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}

        if user_input is not None:
            email = user_input[CONF_EMAIL]
            password = user_input[CONF_PASSWORD]

            await self.async_set_unique_id(email.lower())
            self._abort_if_unique_id_configured()

            session = aiohttp.ClientSession()
            try:
                client = GlowforgeClient(session, email, password)
                await client.async_login()
                machines = await client.async_get_machines()
            except GlowforgeAuthError:
                errors["base"] = "invalid_auth"
            except GlowforgeError:
                errors["base"] = "cannot_connect"
            except Exception:  # noqa: BLE001
                _LOGGER.exception("Unexpected error during Glowforge login")
                errors["base"] = "unknown"
            else:
                if not machines:
                    errors["base"] = "no_machines"
                else:
                    return self.async_create_entry(
                        title=email,
                        data={
                            CONF_EMAIL: email,
                            CONF_PASSWORD: password,
                            "serials": [m["serial"] for m in machines],
                        },
                    )
            finally:
                await session.close()

        return self.async_show_form(
            step_id="user", data_schema=STEP_USER_SCHEMA, errors=errors
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry) -> GlowforgeOptionsFlow:
        return GlowforgeOptionsFlow(config_entry)


class GlowforgeOptionsFlow(OptionsFlow):
    """Handle Glowforge options (poll interval)."""

    def __init__(self, config_entry) -> None:
        self._config_entry = config_entry

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            return self.async_create_entry(data=user_input)

        current_idle = self._config_entry.options.get(
            CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL
        )
        current_active = self._config_entry.options.get(
            CONF_ACTIVE_SCAN_INTERVAL, DEFAULT_ACTIVE_SCAN_INTERVAL
        )
        schema = vol.Schema(
            {
                vol.Required(CONF_SCAN_INTERVAL, default=current_idle): vol.All(
                    vol.Coerce(int), vol.Range(min=5, max=300)
                ),
                vol.Required(
                    CONF_ACTIVE_SCAN_INTERVAL, default=current_active
                ): vol.All(vol.Coerce(int), vol.Range(min=3, max=60)),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema)

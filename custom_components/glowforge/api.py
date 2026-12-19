"""Minimal client for Glowforge's cloud API.

Reverse engineered from an HTTP capture of app.glowforge.com. There is no
official public API, so this talks to the same endpoints the web app uses:

  1. GET  accounts.glowforge.com/users/sign_in     -> HTML page with a CSRF token
  2. POST accounts.glowforge.com/users/sign_in     -> form login, sets session cookies
  3. GET  api.glowforge.com/accounts/v1/auth_token -> short-lived (~5 min) JWT,
                                                       minted from the session cookies
  4. api.glowforge.com/gfcore/...                  -> the actual control/status API,
                                                       authenticated with `Bearer <jwt>`

The JWT expires quickly, so it is refreshed transparently before it goes
stale. If the underlying session cookies themselves expire (weeks), a full
re-login is attempted automatically on a 401.
"""
from __future__ import annotations

import logging
import re
import time
from typing import Any

import aiohttp

from .const import ACCOUNTS_BASE, API_BASE

_LOGGER = logging.getLogger(__name__)

CSRF_RE = re.compile(r'<meta name="csrf-token" content="([^"]+)"')


class GlowforgeError(Exception):
    """Generic Glowforge API error."""


class GlowforgeAuthError(GlowforgeError):
    """Raised when login fails (bad credentials or session expired)."""


class GlowforgeClient:
    """Thin async wrapper around the Glowforge cloud API."""

    def __init__(self, session: aiohttp.ClientSession, email: str, password: str) -> None:
        self._session = session
        self._email = email
        self._password = password
        self._token: str | None = None
        self._token_expires: float = 0.0

    async def async_login(self) -> None:
        """Perform the full cookie-based sign-in flow."""
        async with self._session.get(f"{ACCOUNTS_BASE}/users/sign_in") as resp:
            if resp.status != 200:
                raise GlowforgeAuthError(f"Could not load sign-in page ({resp.status})")
            html = await resp.text()

        match = CSRF_RE.search(html)
        if not match:
            raise GlowforgeAuthError("Could not find CSRF token on sign-in page")
        csrf_token = match.group(1)

        form = {
            "authenticity_token": csrf_token,
            "user[email]": self._email,
            "user[password]": self._password,
            "user[remember_me]": "1",
            "commit": "Sign In",
        }
        async with self._session.post(
            f"{ACCOUNTS_BASE}/users/sign_in", data=form, allow_redirects=False
        ) as resp:
            if resp.status != 302:
                raise GlowforgeAuthError("Invalid email or password")
            location = resp.headers.get("Location", "")
            if "glowforge.com" not in location:
                raise GlowforgeAuthError("Unexpected redirect after sign-in")

        await self._async_refresh_token()

    async def _async_refresh_token(self) -> None:
        async with self._session.get(f"{API_BASE}/accounts/v1/auth_token") as resp:
            if resp.status == 401:
                raise GlowforgeAuthError("Session expired")
            if resp.status != 200:
                raise GlowforgeError(f"Could not fetch auth token ({resp.status})")
            data = await resp.json()
        self._token = data["token"]
        self._token_expires = float(data["expires"])

    async def _async_ensure_token(self) -> str:
        if self._token is None or time.time() >= self._token_expires - 30:
            try:
                await self._async_refresh_token()
            except GlowforgeAuthError:
                await self.async_login()
        assert self._token is not None
        return self._token

    async def _async_request(
        self, method: str, path: str, *, retry: bool = True, **kwargs: Any
    ) -> Any:
        token = await self._async_ensure_token()
        headers = kwargs.pop("headers", {})
        headers["Authorization"] = f"Bearer {token}"
        async with self._session.request(
            method, f"{API_BASE}{path}", headers=headers, **kwargs
        ) as resp:
            if resp.status == 401 and retry:
                await self.async_login()
                return await self._async_request(method, path, retry=False, **kwargs)
            if resp.status >= 400:
                text = await resp.text()
                raise GlowforgeError(f"{method} {path} failed: {resp.status} {text[:200]}")
            if resp.content_type == "application/json" or resp.content_length:
                try:
                    return await resp.json(content_type=None)
                except Exception:  # noqa: BLE001 - some responses are empty/non-JSON
                    return None
            return None

    async def async_get_machines(self) -> list[dict[str, Any]]:
        """Return the list of machines on this account."""
        data = await self._async_request("GET", "/gfcore/users/machines")
        return data.get("machines", []) if data else []

    async def async_get_machine_users(self) -> dict[str, list[dict[str, Any]]]:
        """Return {serial: [user, ...]} for every machine on this account.

        Each user carries name, email, roles, added_at and last_print_at.
        """
        data = await self._async_request(
            "GET", "/gfcore/users/machines.json", params={"include_users": "true"}
        )
        machines = data.get("machines", []) if data else []
        return {m["serial"]: m.get("users") or [] for m in machines if m.get("serial")}

    async def async_get_machine(self, serial: str) -> dict[str, Any]:
        """Return full status/telemetry for a single machine."""
        return await self._async_request("GET", f"/gfcore/users/machines/{serial}")

    async def async_get_materials(self, tube_type: str | None = None) -> list[dict[str, Any]]:
        """Return the Proofgrade material catalog (id -> title/thickness/etc.).

        The endpoint 307-redirects to a static JSON file on the same host,
        which aiohttp follows with the auth header intact.
        """
        params = {"tubeTypes": tube_type} if tube_type else None
        data = await self._async_request("GET", "/gfcore/materials", params=params)
        return data if isinstance(data, list) else []

    async def async_set_air_filter(self, serial: str, attached: bool) -> None:
        """Mark an external air filter as attached (POST) or detached (DELETE)."""
        method = "POST" if attached else "DELETE"
        await self._async_request(method, f"/gfcore/users/machines/{serial}/air_filter")

    async def async_cancel_print(self, print_id: int | str) -> None:
        """Cancel a queued or running print."""
        await self._async_request("DELETE", f"/gfcore/prints/{print_id}.json")

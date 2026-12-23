"""Async client for the OmniRoute API."""

from __future__ import annotations

import aiohttp
from homeassistant.exceptions import HomeAssistantError


class OmniRouteError(HomeAssistantError):
    """Base exception for OmniRoute."""


class CannotConnect(OmniRouteError):
    """Error to indicate we cannot connect."""


class InvalidAuth(OmniRouteError):
    """Error to indicate there is invalid auth."""


class ModelNotFoundError(OmniRouteError):
    """Error to indicate requested model is not found."""


from .client_part1 import _OmniRouteClientPart1Mixin  # noqa: E402
from .client_part2 import _OmniRouteClientPart2Mixin  # noqa: E402


class OmniRouteClient(_OmniRouteClientPart1Mixin, _OmniRouteClientPart2Mixin):
    """Client for interacting with OmniRoute LLM and Audio proxy."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        api_url: str,
        api_key: str | None = None,
        timeout: float = 300.0,
    ) -> None:
        """Initialize the client."""
        self._session = session
        self._api_key = api_key
        self._timeout = timeout
        self._compression_enabled = True

        clean_url = api_url.rstrip("/")
        if clean_url.endswith("/v1"):
            self._v1_url = clean_url
            self._root_url = clean_url[:-3]
        else:
            self._v1_url = f"{clean_url}/v1"
            self._root_url = clean_url

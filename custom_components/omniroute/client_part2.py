"""Extracted methods (part 2) for OmniRouteClient."""

from __future__ import annotations

import asyncio
import time
from typing import TYPE_CHECKING, Any

import aiohttp

from .client import CannotConnect, InvalidAuth, OmniRouteError
from .const import DEFAULT_CASCADES, LOGGER


class _OmniRouteClientPart2Mixin:
    """Mixin part 2 for OmniRouteClient."""

    if TYPE_CHECKING:
        import aiohttp

        _session: aiohttp.ClientSession
        _api_key: str | None
        _timeout: float
        _v1_url: str
        _root_url: str
        _compression_enabled: bool

    @property
    def compression_enabled(self) -> bool:
        """Return whether prompt token compression is enabled."""
        return self._compression_enabled

    @compression_enabled.setter
    def compression_enabled(self, val: bool) -> None:
        """Set token compression state."""
        self._compression_enabled = bool(val)

    @property
    def v1_url(self) -> str:
        """Return the v1 API URL."""
        return self._v1_url

    @property
    def root_url(self) -> str:
        """Return the root URL."""
        return self._root_url

    def _get_headers(self) -> dict[str, str]:
        """Build request headers."""
        headers = {
            "User-Agent": "HomeAssistant-OmniRoute",
            "Accept": "application/json",
        }
        if self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        headers["x-omniroute-compression"] = (
            "true" if self._compression_enabled else "false"
        )
        return headers

    async def async_get_cascades(self) -> list[str]:
        """Fetch active cascades dynamically from OmniRoute /api/combos."""
        url = f"{self._root_url}/api/combos"
        headers = self._get_headers()

        try:
            async with asyncio.timeout(self._timeout):
                async with self._session.get(url, headers=headers) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        combos = (
                            data.get("combos", [])
                            if isinstance(data, dict)
                            else (data if isinstance(data, list) else [])
                        )
                        names = [
                            c["name"]
                            for c in combos
                            if isinstance(c, dict)
                            and "name" in c
                            and not c.get("isHidden", False)
                        ]
                        if names:
                            return names
        except Exception as exc:
            LOGGER.debug("Could not fetch combos from /api/combos: %s", exc)
        return list(DEFAULT_CASCADES)

    async def async_get_models(self) -> list[str]:
        """Fetch available models from OmniRoute."""
        url = f"{self._v1_url}/models"
        headers = self._get_headers()

        try:
            async with asyncio.timeout(self._timeout):
                async with self._session.get(url, headers=headers) as resp:
                    if resp.status == 401:
                        raise InvalidAuth("Invalid authentication token")
                    if resp.status != 200:
                        raise CannotConnect(
                            f"HTTP {resp.status} while fetching models: {await resp.text()}"
                        )
                    data = await resp.json()
                    model_list: list[dict[str, Any]] = data.get("data", [])
                    # Filter models to only include those configured and active
                    available_models = [
                        m["id"]
                        for m in model_list
                        if "id" in m and not m.get("id", "").startswith("meta-")
                    ]
                    return sorted(available_models)
        except (TimeoutError, aiohttp.ClientError) as err:
            raise CannotConnect(f"Connection error fetching models: {err}") from err
        except InvalidAuth:
            raise
        except Exception as err:
            raise OmniRouteError(f"Unexpected error fetching models: {err}") from err

    async def async_get_quotas(self) -> dict[str, Any]:
        """Fetch provider quotas (AGH, GH, GHE, Jules, Gemini, etc.)."""
        url = f"{self._root_url}/api/quotas"
        headers = self._get_headers()

        try:
            async with asyncio.timeout(10.0):
                async with self._session.get(url, headers=headers) as resp:
                    if resp.status == 200:
                        data = await resp.json()
                        if isinstance(data, dict):
                            return data
        except Exception as exc:
            LOGGER.debug("Quotas endpoint unavailable: %s", exc)

        # Fallback empty quotas structure
        return {"quotas": {}, "providers": {}}

    async def _async_get_server_version(self) -> str | None:
        """Attempt to fetch version from OmniRoute server endpoints."""
        headers = self._get_headers()
        for endpoint in (
            f"{self._root_url}/api/system/version",
            f"{self._root_url}/api/version",
        ):
            try:
                async with asyncio.timeout(3.0):
                    async with self._session.get(endpoint, headers=headers) as resp:
                        if resp.status == 200:
                            data = await resp.json()
                            if isinstance(data, dict):
                                val = data.get("version") or data.get("current")
                                if val:
                                    return str(val)
            except Exception as exc:
                LOGGER.debug("Error checking version at %s: %s", endpoint, exc)
                continue
        return None

    async def async_check_health(self) -> dict[str, Any]:
        """Check gateway health and measure latency."""
        health_url = f"{self._root_url}/api/health"
        headers = self._get_headers()
        start = time.perf_counter()

        try:
            async with asyncio.timeout(10.0):
                async with self._session.get(health_url, headers=headers) as resp:
                    latency_ms = round((time.perf_counter() - start) * 1000, 2)
                    if resp.status == 200:
                        try:
                            health_data = await resp.json()
                            if isinstance(health_data, dict):
                                health_data["latency_ms"] = latency_ms
                                health_data["reachable"] = True
                                if "version" not in health_data:
                                    s_ver = await self._async_get_server_version()
                                    if s_ver:
                                        health_data["version"] = s_ver
                                return health_data
                        except Exception as exc:
                            LOGGER.debug("Could not parse /api/health JSON: %s", exc)
                        s_ver = await self._async_get_server_version()
                        return {
                            "status": "ok",
                            "latency_ms": latency_ms,
                            "reachable": True,
                            "version": s_ver,
                        }
        except Exception as exc:
            LOGGER.debug("Health endpoint /api/health unavailable: %s", exc)

        # Fallback to /v1/models
        start = time.perf_counter()
        try:
            models = await self.async_get_models()
            latency_ms = round((time.perf_counter() - start) * 1000, 2)
            server_version = await self._async_get_server_version()

            return {
                "status": "ok",
                "latency_ms": latency_ms,
                "reachable": True,
                "models_count": len(models),
                "version": server_version,
            }
        except Exception as err:
            return {
                "status": "offline",
                "latency_ms": None,
                "reachable": False,
                "version": None,
                "error": str(err),
            }

"""Config flow for OmniRoute integration."""

from __future__ import annotations

from typing import Any

import voluptuous as vol
from homeassistant import config_entries
from homeassistant.config_entries import ConfigFlowResult
from homeassistant.core import callback
from homeassistant.helpers import aiohttp_client, llm, selector

from .client import CannotConnect, InvalidAuth, OmniRouteClient, OmniRouteError
from .config_flow_base import (
    BaseConfigFlow,
    BaseOptionsFlow,
    build_password_selector,
    build_url_selector,
)
from .config_flow_options import build_options_schema
from .const import (
    CONF_API_KEY,
    CONF_API_URL,
    DEFAULT_API_URL,
    DEFAULT_NAME,
    DEFAULT_SYS1_MODEL,
    DEFAULT_SYS2_MODEL,
    DOMAIN,
    LOGGER,
)

STEP_USER_DATA_SCHEMA = vol.Schema(
    {
        vol.Required(CONF_API_URL, default=DEFAULT_API_URL): build_url_selector(),
        vol.Optional(CONF_API_KEY): build_password_selector(),
    }
)


class OmniRouteConfigFlow(BaseConfigFlow, domain=DOMAIN):
    """Handle a config flow for OmniRoute."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle the initial step."""
        errors: dict[str, str] = {}

        if user_input is not None:
            api_url = user_input[CONF_API_URL].rstrip("/")
            api_key = user_input.get(CONF_API_KEY)
            is_reauth = getattr(self, "source", None) == getattr(
                config_entries, "SOURCE_REAUTH", "reauth"
            )

            if not is_reauth:
                await self.async_set_unique_id(api_url.lower())
                self._abort_if_unique_id_configured()

            session = aiohttp_client.async_get_clientsession(self.hass)
            client = OmniRouteClient(session=session, api_url=api_url, api_key=api_key)

            try:
                await client.async_get_models()
            except InvalidAuth:
                errors["base"] = "invalid_auth"
            except CannotConnect:
                errors["base"] = "cannot_connect"
            except OmniRouteError as err:
                LOGGER.error("OmniRoute error during setup: %s", err)
                errors["base"] = "cannot_connect"
            except Exception as exc:  # noqa: BLE001
                LOGGER.exception("Unexpected exception during setup: %s", exc)
                errors["base"] = "unknown"
            else:
                if is_reauth and hasattr(self, "_get_reauth_entry"):
                    return self.async_update_reload_and_abort(
                        self._get_reauth_entry(),
                        data_updates=user_input,
                    )
                return await self.async_finish_with_privacy(
                    title=DEFAULT_NAME,
                    data=user_input,
                )

        return self.async_show_form(
            step_id="user",
            data_schema=STEP_USER_DATA_SCHEMA,
            errors=errors,
        )

    async def async_step_reauth(self, entry_data: dict[str, Any]) -> ConfigFlowResult:
        """Handle reauthorization request."""
        return await self.async_step_user()

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Handle reconfiguration of endpoint URL and API key."""
        errors: dict[str, str] = {}
        entry = self._get_reconfigure_entry()

        if user_input is not None:
            api_url = user_input[CONF_API_URL].rstrip("/")
            api_key = user_input.get(CONF_API_KEY)
            if api_key is None or api_key == "":
                api_key = entry.data.get(CONF_API_KEY)

            session = aiohttp_client.async_get_clientsession(self.hass)
            client = OmniRouteClient(session=session, api_url=api_url, api_key=api_key)

            try:
                await client.async_get_models()
            except InvalidAuth:
                errors["base"] = "invalid_auth"
            except CannotConnect:
                errors["base"] = "cannot_connect"
            except OmniRouteError as err:
                LOGGER.error("OmniRoute error during reconfigure: %s", err)
                errors["base"] = "cannot_connect"
            except Exception as exc:  # noqa: BLE001
                LOGGER.exception("Unexpected exception during reconfigure: %s", exc)
                errors["base"] = "unknown"
            else:
                if api_url.lower() != (entry.unique_id or "").lower():
                    await self.async_set_unique_id(api_url.lower())
                    self._abort_if_unique_id_configured()
                data_updates: dict[str, Any] = {CONF_API_URL: api_url}
                if CONF_API_KEY in user_input and user_input[CONF_API_KEY]:
                    data_updates[CONF_API_KEY] = user_input[CONF_API_KEY]
                elif api_key is not None:
                    data_updates[CONF_API_KEY] = api_key
                return self.async_update_reload_and_abort(
                    entry,
                    data_updates=data_updates,
                )

        reconfigure_schema = vol.Schema(
            {
                vol.Required(
                    CONF_API_URL,
                    default=entry.data.get(CONF_API_URL, DEFAULT_API_URL),
                ): build_url_selector(),
                vol.Optional(CONF_API_KEY): build_password_selector(),
            }
        )
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=reconfigure_schema,
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(
        config_entry: config_entries.ConfigEntry,
    ) -> config_entries.OptionsFlow:
        """Create the options flow."""
        return OmniRouteOptionsFlow()


class OmniRouteOptionsFlow(BaseOptionsFlow):
    """Handle options flow for OmniRoute."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Manage the options."""
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)

        models: list[str] = []
        if (
            DOMAIN in self.hass.data
            and self.config_entry.entry_id in self.hass.data[DOMAIN]
        ):
            coordinator = self.hass.data[DOMAIN][self.config_entry.entry_id].get(
                "coordinator"
            )
            if coordinator and getattr(coordinator, "models", None):
                models = sorted(set(coordinator.models))
        if not models:
            models = [DEFAULT_SYS2_MODEL, DEFAULT_SYS1_MODEL]
        for cascade in (DEFAULT_SYS2_MODEL, DEFAULT_SYS1_MODEL):
            if cascade not in models:
                models.insert(0, cascade)

        try:
            hass_api_options = [
                selector.SelectOptionDict(value=api.id, label=api.name)
                for api in llm.async_get_apis(self.hass)
            ]
        except Exception:  # noqa: BLE001
            hass_api_options = []

        schema = build_options_schema(
            self.config_entry.options, models, hass_api_options
        )
        return self.async_show_form(step_id="init", data_schema=schema)

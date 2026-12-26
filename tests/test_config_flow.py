"""Test OmniRoute config flow."""

from unittest.mock import AsyncMock, patch

import pytest

from custom_components.omniroute.client import (
    CannotConnect,
    InvalidAuth,
)
from custom_components.omniroute.config_flow import OmniRouteConfigFlow
from custom_components.omniroute.const import (
    CONF_API_KEY,
    CONF_API_URL,
    CONF_CHAT_MODEL,
    DEFAULT_API_URL,
)


@pytest.mark.asyncio
async def test_flow_user_init(hass):
    """Test initial user step."""
    flow = OmniRouteConfigFlow()
    flow.hass = hass

    result = await flow.async_step_user()
    assert result["type"] == "form"
    assert result["step_id"] == "user"


@pytest.mark.asyncio
async def test_flow_user_success(hass, expected_lingering_timers):
    """Test successful user configuration."""
    flow = OmniRouteConfigFlow()
    flow.hass = hass

    with patch(
        "custom_components.omniroute.config_flow.OmniRouteClient.async_get_models",
        new_callable=AsyncMock,
        return_value=["chat-cascade", "coding-cascade"],
    ):
        result = await flow.async_step_user(
            {
                CONF_API_URL: DEFAULT_API_URL,
                CONF_API_KEY: "secret-token",
            }
        )
        if result["type"] == "form" and result.get("step_id") == "privacy":
            result = await flow.async_step_privacy({"privacy_accepted": True})
        assert result["type"] == "create_entry"
        assert result["title"] == "OmniRoute"
        assert result["data"][CONF_API_URL] == DEFAULT_API_URL


@pytest.mark.asyncio
async def test_flow_user_invalid_auth(hass):
    """Test authentication error in config flow."""
    flow = OmniRouteConfigFlow()
    flow.hass = hass

    with patch(
        "custom_components.omniroute.config_flow.OmniRouteClient.async_get_models",
        side_effect=InvalidAuth("Invalid key"),
    ):
        result = await flow.async_step_user(
            {
                CONF_API_URL: DEFAULT_API_URL,
                CONF_API_KEY: "bad-token",
            }
        )
        assert result["type"] == "form"
        assert result["errors"]["base"] == "invalid_auth"


@pytest.mark.asyncio
async def test_flow_user_cannot_connect(hass):
    """Test connection error in config flow."""
    flow = OmniRouteConfigFlow()
    flow.hass = hass

    with patch(
        "custom_components.omniroute.config_flow.OmniRouteClient.async_get_models",
        side_effect=CannotConnect("Offline"),
    ):
        result = await flow.async_step_user(
            {
                CONF_API_URL: "http://invalid-host:20128/v1",
            }
        )
        assert result["type"] == "form"
        assert result["errors"]["base"] == "cannot_connect"


@pytest.mark.asyncio
async def test_flow_user_unknown_error(hass):
    """Test unexpected exception in config flow."""
    flow = OmniRouteConfigFlow()
    flow.hass = hass

    with patch(
        "custom_components.omniroute.config_flow.OmniRouteClient.async_get_models",
        side_effect=RuntimeError("Unexpected crash"),
    ):
        result = await flow.async_step_user(
            {
                CONF_API_URL: DEFAULT_API_URL,
            }
        )
        assert result["type"] == "form"
        assert result["errors"]["base"] == "unknown"


@pytest.mark.asyncio
async def test_flow_reauth(hass):
    """Test reauthentication step."""
    flow = OmniRouteConfigFlow()
    flow.hass = hass

    result = await flow.async_step_reauth({})
    assert result["type"] == "form"
    assert result["step_id"] == "user"


@pytest.mark.asyncio
async def test_options_flow(hass, mock_config_entry):
    """Test options flow form and save."""
    options_flow = OmniRouteConfigFlow.async_get_options_flow(mock_config_entry)
    # Home Assistant's flow manager attaches the entry after creating the flow.
    mock_config_entry.add_to_hass(hass)
    options_flow.handler = mock_config_entry.entry_id
    options_flow._config_entry = mock_config_entry
    options_flow.hass = hass

    # Form rendering
    result = await options_flow.async_step_init()
    assert result["type"] == "form"
    assert result["step_id"] == "init"

    # Save options
    save_result = await options_flow.async_step_init(
        {
            CONF_CHAT_MODEL: "fast-cascade",
        }
    )
    assert save_result["type"] == "create_entry"
    assert save_result["data"][CONF_CHAT_MODEL] == "fast-cascade"


@pytest.mark.asyncio
async def test_flow_reconfigure_form_and_success(hass, mock_config_entry):
    """Test reconfigure step renders pre-filled form and updates entry."""
    mock_config_entry.add_to_hass(hass)
    flow = OmniRouteConfigFlow()
    flow.hass = hass
    flow.context = {"source": "reconfigure", "entry_id": mock_config_entry.entry_id}
    flow._get_reconfigure_entry = lambda: mock_config_entry  # type: ignore[method-assign]

    form = await flow.async_step_reconfigure()
    assert form["type"] == "form"
    assert form["step_id"] == "reconfigure"

    with patch(
        "custom_components.omniroute.config_flow.OmniRouteClient.async_get_models",
        new_callable=AsyncMock,
        return_value=["chat-cascade"],
    ):
        result = await flow.async_step_reconfigure(
            {
                CONF_API_URL: "http://omniroute:20128/v1",
                CONF_API_KEY: "",
            }
        )
    assert result["type"] == "abort"
    assert result["reason"] == "reconfigure_successful"
    assert mock_config_entry.data[CONF_API_KEY] == "test-key-123"


@pytest.mark.asyncio
async def test_flow_reconfigure_errors(hass, mock_config_entry):
    """Test reconfigure step surfaces connection and auth errors."""
    mock_config_entry.add_to_hass(hass)
    flow = OmniRouteConfigFlow()
    flow.hass = hass
    flow.context = {"source": "reconfigure", "entry_id": mock_config_entry.entry_id}
    flow._get_reconfigure_entry = lambda: mock_config_entry  # type: ignore[method-assign]

    with patch(
        "custom_components.omniroute.config_flow.OmniRouteClient.async_get_models",
        side_effect=CannotConnect("Offline"),
    ):
        res = await flow.async_step_reconfigure(
            {CONF_API_URL: "http://omniroute:20128/v1"}
        )
    assert res["type"] == "form"
    assert res["errors"]["base"] == "cannot_connect"

    with patch(
        "custom_components.omniroute.config_flow.OmniRouteClient.async_get_models",
        side_effect=InvalidAuth("Bad key"),
    ):
        res = await flow.async_step_reconfigure(
            {CONF_API_URL: "http://omniroute:20128/v1", CONF_API_KEY: "bad"}
        )
    assert res["type"] == "form"
    assert res["errors"]["base"] == "invalid_auth"

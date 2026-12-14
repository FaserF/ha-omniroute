"""Regression tests for HA 2026 runtime compatibility in OmniRoute."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.components.conversation import ConversationInput
from homeassistant.components.stt import (
    AudioBitRates,
    AudioChannels,
    AudioCodecs,
    AudioFormats,
    AudioSampleRates,
    SpeechMetadata,
    SpeechResultState,
)

from custom_components.omniroute.binary_sensor import (
    BINARY_SENSORS,
    OmniRouteBinarySensor,
)
from custom_components.omniroute.button import OmniRouteRefreshButton
from custom_components.omniroute.const import CONF_CHAT_MODEL, CONF_SYS1_PROMPT
from custom_components.omniroute.dual_ai import async_process_dual_ai
from custom_components.omniroute.select import OmniRouteActiveCascadeSelect
from custom_components.omniroute.sensor import SENSOR_DESCRIPTIONS, OmniRouteSensor
from custom_components.omniroute.stt import OmniRouteSTTEntity


def test_button_and_stt_do_not_override_final_state(mock_config_entry) -> None:
    """ButtonEntity and SpeechToTextEntity must not define custom state properties."""
    assert "state" not in OmniRouteRefreshButton.__dict__
    assert "state" not in OmniRouteSTTEntity.__dict__


def test_sensor_and_binary_sensor_handle_null_nested_dicts(mock_config_entry) -> None:
    """Sensors and binary sensors must not crash when analytics/quotas/providers are None."""
    coord = MagicMock()
    coord.data = {
        "status": "ok",
        "reachable": True,
        "healthy": True,
        "latency_ms": 12.0,
        "active_cascades": None,
        "models_count": 0,
        "models": None,
        "quotas": None,
        "providers": None,
        "analytics": None,
        "daily_cost": None,
        "daily_tokens": None,
    }
    sensors = {
        d.key: OmniRouteSensor(coord, mock_config_entry, d) for d in SENSOR_DESCRIPTIONS
    }
    assert sensors["daily_tokens"].native_value == 0
    assert sensors["daily_cost"].native_value == 0.0
    assert sensors["quota_health"].native_value == "optimal"
    assert sensors["active_cascades"].native_value == 0
    assert sensors["quota_reset"].native_value == "Optimal"

    bins = {
        d.key: OmniRouteBinarySensor(coord, mock_config_entry, d)
        for d in BINARY_SENSORS
    }
    assert bins["provider_gemini"].is_on is True
    assert bins["healthy"].extra_state_attributes == {
        "status": "ok",
        "active_cascades_count": 0,
    }


def test_select_preserves_configured_model_outside_cascades(mock_config_entry) -> None:
    """Active cascade selector keeps the configured chat_model in options."""
    coord = MagicMock()
    coord.data = {"active_cascades": ["chat-cascade"], "models": ["gpt-4o"]}
    mock_config_entry.options = {CONF_CHAT_MODEL: "gpt-4o"}
    sel = OmniRouteActiveCascadeSelect(coord, mock_config_entry)
    assert "gpt-4o" in sel.options
    assert sel.current_option == "gpt-4o"


@pytest.mark.asyncio
async def test_stt_ogg_not_wrapped_in_riff(mock_config_entry) -> None:
    """OGG/OPUS audio must not be wrapped inside a WAV RIFF header."""
    client = MagicMock()
    client.async_speech_to_text = AsyncMock(return_value="Hello")
    coord = MagicMock()
    coord.data = {"version": "1.0.0"}
    entity = OmniRouteSTTEntity(mock_config_entry, client, coord)

    ogg_bytes = b"OggS\x00\x02dummyopus"

    async def stream():
        yield ogg_bytes

    meta = SpeechMetadata(
        language="en",
        format=AudioFormats.OGG,
        codec=AudioCodecs.OPUS,
        bit_rate=AudioBitRates.BITRATE_16,
        sample_rate=AudioSampleRates.SAMPLERATE_16000,
        channel=AudioChannels.CHANNEL_MONO,
    )
    res = await entity.async_process_audio_stream(meta, stream())
    assert res.result == SpeechResultState.SUCCESS
    assert client.async_speech_to_text.call_args.kwargs["audio_data"] == ogg_bytes


@pytest.mark.asyncio
async def test_dual_ai_handles_braces_in_prompt(mock_config_entry) -> None:
    """Custom prompts with JSON/Jinja braces must not raise KeyError/ValueError."""
    hass = MagicMock()
    hass.states.async_all.return_value = []
    entry = MagicMock()
    entry.options = {CONF_SYS1_PROMPT: 'Room {room} {"json": 1} {{ now() }}'}
    client = MagicMock()
    client.async_chat_completion = AsyncMock(
        return_value={"choices": [{"message": {"content": "CHAT"}}]}
    )
    user_input = ConversationInput(
        text="Hi", context=MagicMock(), conversation_id="c1", language="en"
    )
    with (
        patch(
            "custom_components.omniroute.dual_ai.er.async_get", return_value=MagicMock()
        ),
        patch(
            "custom_components.omniroute.dual_ai.ar.async_get", return_value=MagicMock()
        ),
        patch(
            "custom_components.omniroute.dual_ai.dr.async_get", return_value=MagicMock()
        ),
        patch(
            "custom_components.omniroute.dual_ai.service_helper.async_get_all_descriptions",
            AsyncMock(return_value={}),
        ),
    ):
        res = await async_process_dual_ai(hass, entry, client, user_input)
    assert res.conversation_id == "c1"

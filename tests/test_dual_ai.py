"""Unit tests for System 1 & 2 Dual-AI integration in OmniRoute."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from homeassistant.components.conversation import ConversationInput

from custom_components.omniroute.const import (
    CONF_DUAL_AI_ENABLED,
    CONF_DUAL_AI_EXPOSED_ONLY,
    CONF_DUAL_AI_GRANULARITY,
    CONF_DUAL_AI_MAX_CHOICES,
    CONF_SYS1_MODEL,
    CONF_SYS2_MODEL,
)
from custom_components.omniroute.dual_ai import (
    _build_choices,
    async_process_dual_ai,
    extract_light_attributes,
    is_decision_model,
    normalize_text,
    strip_thinking,
)


def _make_state(entity_id: str, state: str, friendly_name: str) -> SimpleNamespace:
    return SimpleNamespace(
        entity_id=entity_id,
        state=state,
        attributes={"friendly_name": friendly_name},
    )


def _make_hass(states: list[SimpleNamespace]) -> MagicMock:
    hass = MagicMock()
    hass.states.async_all.return_value = states
    state_map = {s.entity_id: s for s in states}
    hass.states.get.side_effect = state_map.get
    hass.services.async_call = AsyncMock(return_value=None)
    return hass


def _spoken_text(response: Any) -> str:
    speech = getattr(response, "speech", None)
    if isinstance(speech, dict):
        plain = speech.get("plain")
        if isinstance(plain, dict) and isinstance(plain.get("speech"), str):
            return plain["speech"]
    if isinstance(speech, str):
        return speech
    call_args = getattr(getattr(response, "async_set_speech", None), "call_args", None)
    if call_args and call_args.args:
        return str(call_args.args[0])
    return ""


def test_text_helpers_and_decision_model_detection() -> None:
    """Verify curly quote normalization, think-block stripping, and decider detection."""
    assert normalize_text("Desk LED\u2019s") == "Desk LED's"
    assert strip_thinking("<think>reasoning</think>Done.") == "Done."
    assert is_decision_model("perplexity/pplx-decider-v1")
    assert is_decision_model("liquid/d1.1")
    assert not is_decision_model("auto/system1-router")


def test_extract_light_attributes() -> None:
    """Verify brightness, kelvin presets, and RGB color extraction."""
    state = _make_state("light.desk", "on", "Desk Light")
    attrs = extract_light_attributes("Set desk light to 45% warm white", state)
    assert attrs["brightness_pct"] == 45
    assert attrs["color_temp_kelvin"] == 2700

    rgb_attrs = extract_light_attributes("Make desk light blue", state)
    assert rgb_attrs["rgb_color"] == [0, 0, 255]


@pytest.mark.asyncio
async def test_build_choices_granularity_and_exposed_filter() -> None:
    """Verify exposed-only filter, unavailable exclusion, granularity, and 255 cap."""
    states = [
        _make_state("light.living", "on", "Living Room Light"),
        _make_state("light.secret", "off", "Secret Server Switch"),
        _make_state("light.dead", "unavailable", "Dead Bulb"),
    ]
    hass = _make_hass(states)

    with (
        patch(
            "custom_components.omniroute.dual_ai._is_entity_exposed",
            side_effect=lambda _h, eid: eid != "light.secret",
        ),
        patch(
            "custom_components.omniroute.dual_ai.er.async_get",
            return_value=MagicMock(async_get=lambda _: None),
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
        choices, action_map = await _build_choices(
            hass,
            "living room",
            "Living Room",
            exposed_only=True,
            granularity="state_aware",
            max_choices=255,
        )

    assert "CHAT" in choices
    assert any("TURN_OFF light.living" in c for c in choices)
    assert not any("light.secret" in c for c in choices)
    assert not any("light.dead" in c for c in choices)
    assert action_map["CHAT"]["domain"] == "chat"


@pytest.mark.asyncio
async def test_dual_ai_executes_light_and_calls_sys2() -> None:
    """Verify System 1 routes to light service with attributes and System 2 replies."""
    states = [_make_state("light.desk", "on", "Desk Light")]
    hass = _make_hass(states)

    entry = MagicMock()
    entry.options = {
        CONF_DUAL_AI_ENABLED: True,
        CONF_SYS1_MODEL: "auto/system1-router",
        CONF_SYS2_MODEL: "auto/smart",
        CONF_DUAL_AI_EXPOSED_ONLY: True,
        CONF_DUAL_AI_GRANULARITY: "state_aware",
        CONF_DUAL_AI_MAX_CHOICES: 255,
    }

    client = MagicMock()
    client.async_chat_completion = AsyncMock(
        side_effect=[
            {"choices": [{"message": {"content": "TURN_OFF light.desk (Desk Light)"}}]},
            {
                "choices": [
                    {
                        "message": {
                            "content": "<think>ok</think>Desk light set to 50% blue."
                        }
                    }
                ]
            },
        ]
    )

    user_input = ConversationInput(
        text="Set desk light to 50% blue",
        context=MagicMock(),
        conversation_id="conv-1",
        device_id=None,
        language="en",
    )

    with (
        patch(
            "custom_components.omniroute.dual_ai._is_entity_exposed", return_value=True
        ),
        patch(
            "custom_components.omniroute.dual_ai.er.async_get",
            return_value=MagicMock(async_get=lambda _: None),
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
        result = await async_process_dual_ai(hass, entry, client, user_input)

    # state_aware offered TURN_OFF because light was on, but user asked for 50% blue -> turn_on override
    hass.services.async_call.assert_awaited_once_with(
        "light",
        "turn_on",
        {"entity_id": "light.desk", "brightness_pct": 50, "rgb_color": [0, 0, 255]},
        blocking=True,
    )
    assert _spoken_text(result.response) == "Desk light set to 50% blue."


@pytest.mark.asyncio
async def test_dual_ai_weather_daily_and_hourly() -> None:
    """Verify GET_WEATHER fetches both daily and hourly forecasts."""
    states = [_make_state("weather.home", "sunny", "Home Weather")]
    hass = _make_hass(states)
    hass.services.async_call = AsyncMock(
        side_effect=[
            {"weather.home": {"forecast": [{"temp": 20}]}},
            {"weather.home": {"forecast": [{"temp": 18}]}},
        ]
    )
    entry = MagicMock()
    entry.options = {
        CONF_DUAL_AI_ENABLED: True,
        CONF_SYS1_MODEL: "auto/system1-router",
        CONF_SYS2_MODEL: "auto/smart",
    }
    client = MagicMock()
    client.async_chat_completion = AsyncMock(
        side_effect=[
            {
                "choices": [
                    {"message": {"content": "GET_WEATHER weather.home (Home Weather)"}}
                ]
            },
            {"choices": [{"message": {"content": "It is sunny, high 20C."}}]},
        ]
    )
    user_input = ConversationInput(
        text="What is the weather today?",
        context=MagicMock(),
        conversation_id="conv-w",
        device_id=None,
        language="en",
    )
    with (
        patch(
            "custom_components.omniroute.dual_ai._is_entity_exposed", return_value=True
        ),
        patch(
            "custom_components.omniroute.dual_ai.er.async_get",
            return_value=MagicMock(async_get=lambda _: None),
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
        result = await async_process_dual_ai(hass, entry, client, user_input)

    assert hass.services.async_call.await_count == 2
    assert _spoken_text(result.response) == "It is sunny, high 20C."

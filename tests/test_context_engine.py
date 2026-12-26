"""Unit tests for the OmniRoute deterministic Adaptive Context Phase Engine."""

from __future__ import annotations

from datetime import UTC, datetime
from types import SimpleNamespace
from unittest.mock import MagicMock

from custom_components.omniroute.context_engine import compute_context_phase


def _state(entity_id: str, state: str, attrs: dict | None = None) -> SimpleNamespace:
    return SimpleNamespace(entity_id=entity_id, state=state, attributes=attrs or {})


def _hass(states: list[SimpleNamespace]) -> MagicMock:
    hass = MagicMock()
    hass.states.async_all.return_value = states
    return hass


def test_commute_alert_takes_highest_priority() -> None:
    hass = _hass(
        [
            _state("sun.sun", "above_horizon"),
            _state("weather.home", "sunny", {"temperature": 18}),
            _state("binary_sensor.sbahn_delay", "on"),
        ]
    )
    res = compute_context_phase(hass, now=datetime(2026, 12, 21, 12, 0, tzinfo=UTC))
    assert res["phase"] == "commute_alert"
    assert res["transit_alert_active"] is True
    assert res["layout_slots"][0] == "alerts"
    assert res["show_commute"] is True


def test_evening_dark_shows_lights_and_media() -> None:
    hass = _hass(
        [
            _state("sun.sun", "below_horizon"),
            _state("weather.home", "clear-night", {"temperature": 1.0}),
            _state("light.living", "on"),
            _state("cover.wz", "closed"),
        ]
    )
    res = compute_context_phase(hass, now=datetime(2026, 12, 20, 19, 30, tzinfo=UTC))
    assert res["phase"] == "evening_dark"
    assert res["show_lights"] is True
    assert res["show_covers"] is False
    assert res["show_weather_forecast"] is True  # cold <= 2.0
    assert res["show_media"] is True


def test_day_bright_hides_lights_when_all_off() -> None:
    hass = _hass(
        [
            _state("sun.sun", "above_horizon"),
            _state("weather.home", "sunny", {"temperature": 22.0}),
            _state("light.living", "off"),
            _state("cover.wz", "open"),
        ]
    )
    # Wednesday 13:00
    res = compute_context_phase(hass, now=datetime(2026, 12, 23, 13, 0, tzinfo=UTC))
    assert res["phase"] == "day_bright"
    assert res["show_lights"] is False
    assert res["show_covers"] is True
    assert res["show_weather_forecast"] is False
    assert res["show_commute"] is False


def test_rainy_home_and_weekend_relax_with_habits() -> None:
    hass = _hass(
        [
            _state("sun.sun", "above_horizon"),
            _state("weather.home", "rainy", {"temperature": 8.0}),
            _state("calendar.family", "on"),
        ]
    )
    # Saturday 11:00
    res = compute_context_phase(
        hass,
        habits={"top_hours": ["5-11"], "top_actions": ["cover.wz"]},
        now=datetime(2026, 12, 26, 11, 0, tzinfo=UTC),
    )
    assert res["phase"] == "rainy_home"
    assert res["is_weekend"] is True
    assert res["show_weather_forecast"] is True
    assert res["show_weekend_agenda"] is True
    assert res["top_habit_hours"] == ["5-11"]
    assert res["top_habit_actions"] == ["cover.wz"]


def test_night_and_morning_weekday_phases() -> None:
    hass_night = _hass([_state("sun.sun", "below_horizon")])
    assert (
        compute_context_phase(hass_night, now=datetime(2026, 12, 21, 2, 0, tzinfo=UTC))[
            "phase"
        ]
        == "night"
    )

    hass_morning = _hass(
        [
            _state("sun.sun", "above_horizon"),
            _state("weather.home", "cloudy", {"temperature": 6.0}),
        ]
    )
    res = compute_context_phase(
        hass_morning, now=datetime(2026, 12, 21, 7, 30, tzinfo=UTC)
    )
    assert res["phase"] == "morning_weekday"
    assert res["show_commute"] is True
    assert res["show_weather_forecast"] is True


def test_skips_irrelevant_domains_and_hidden_entities() -> None:
    """Ensure irrelevant domains bypass entity registry & attribute reads."""
    ent_reg = MagicMock()
    ent_reg.async_get.side_effect = lambda eid: (
        SimpleNamespace(hidden_by="user", disabled_by=None)
        if eid == "light.hidden"
        else None
    )

    class GuardedState:
        def __init__(self, entity_id: str, state: str) -> None:
            self.entity_id = entity_id
            self.state = state

        @property
        def attributes(self) -> dict:
            raise AssertionError(f"attributes accessed on {self.entity_id}")

    hass = _hass(
        [
            GuardedState("sensor.power_usage", "1234"),
            GuardedState("automation.morning", "on"),
            GuardedState("light.visible", "on"),
            GuardedState("light.hidden", "on"),
            _state("sun.sun", "above_horizon"),
            _state("weather.home", "sunny", {"temperature": 21.0}),
        ]
    )
    hass.data = {"entity_registry": ent_reg}

    res = compute_context_phase(hass, now=datetime(2026, 12, 23, 13, 0, tzinfo=UTC))
    assert res["lights_on_count"] == 1
    assert res["temperature"] == 21.0
    called_eids = [call.args[0] for call in ent_reg.async_get.call_args_list]
    assert "sensor.power_usage" not in called_eids
    assert "automation.morning" not in called_eids

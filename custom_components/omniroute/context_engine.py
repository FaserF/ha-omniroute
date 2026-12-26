"""Deterministic, zero-token Adaptive Context Phase & Layout Engine for OmniRoute."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any

from homeassistant.core import HomeAssistant

_RELEVANT_DOMAINS = frozenset(
    {
        "sun",
        "weather",
        "light",
        "cover",
        "media_player",
        "calendar",
        "binary_sensor",
    }
)
_RAIN_OR_STORM = frozenset(
    {
        "rainy",
        "pouring",
        "lightning",
        "lightning-rainy",
        "snowy",
        "snowy-rainy",
        "hail",
        "exceptional",
    }
)
_NOISY_STATES = frozenset({"unavailable", "unknown", "none", ""})
_TRANSIT_KEYWORDS = (
    "delay",
    "cancellation",
    "cancel",
    "disrupt",
    "verspaet",
    "ausfall",
)


def _parse_temperature(raw: Any) -> float | None:
    if raw is None or raw == "":
        return None
    try:
        return float(raw)
    except (TypeError, ValueError):
        return None


def _get_entity_registry(hass: HomeAssistant) -> Any | None:
    """Return entity registry lookup object when available, else None."""
    data = getattr(hass, "data", None)
    if not isinstance(data, dict):
        return None
    ent_reg = data.get("entity_registry")
    if ent_reg is None or not callable(getattr(ent_reg, "async_get", None)):
        return None
    return ent_reg


def _is_entry_visible(ent_reg: Any | None, entity_id: str) -> bool:
    """Return False when entity is hidden or disabled in the Entity Registry."""
    if ent_reg is None:
        return True
    entry = ent_reg.async_get(entity_id)
    if entry is None:
        return True
    return not (
        getattr(entry, "hidden_by", None) or getattr(entry, "disabled_by", None)
    )


def compute_context_phase(
    hass: HomeAssistant,
    *,
    habits: dict[str, Any] | None = None,
    weather_entity: str | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Classify current home context into a phase, UI visibility flags, and ordered slots.

    Pure and deterministic (zero LLM calls, zero latency), so dashboards react instantly
    to weather, daylight, time of day, weekday vs. weekend, calendar, active devices,
    and locally learned usage habits.
    """
    ts = now or datetime.now(UTC)
    if ts.tzinfo is None:
        ts = ts.replace(tzinfo=UTC)
    hour = ts.hour
    weekday = ts.weekday()  # 0=Mon .. 6=Sun
    is_weekend = weekday >= 5

    sun_state: str | None = None
    weather_state: str | None = None
    temperature: float | None = None
    lights_on_count = 0
    open_covers_count = 0
    active_media_count = 0
    active_calendar_today = False
    transit_alert_active = False

    ent_reg = _get_entity_registry(hass)
    for state in hass.states.async_all():
        eid = state.entity_id
        dom = getattr(state, "domain", None) or eid.partition(".")[0]
        if dom not in _RELEVANT_DOMAINS:
            continue
        if dom == "sun" and sun_state is not None:
            continue
        if dom == "calendar" and active_calendar_today:
            continue
        if dom == "binary_sensor":
            if transit_alert_active:
                continue
            eid_low = eid.lower()
            if not any(k in eid_low for k in _TRANSIT_KEYWORDS):
                continue

        st_raw = state.state
        st_low = st_raw.lower() if isinstance(st_raw, str) else str(st_raw).lower()
        if st_low in _NOISY_STATES:
            continue

        if not _is_entry_visible(ent_reg, eid):
            continue

        if dom == "sun":
            sun_state = st_low
        elif dom == "weather":
            if weather_entity == eid or (
                weather_entity is None and weather_state is None
            ):
                weather_state = st_low
                attrs = state.attributes
                temperature = (
                    _parse_temperature(attrs.get("temperature"))
                    if attrs is not None
                    else None
                )
        elif dom == "light" and st_low == "on":
            lights_on_count += 1
        elif dom == "cover" and st_low in ("open", "opening"):
            open_covers_count += 1
        elif dom == "media_player" and st_low in ("playing", "paused"):
            active_media_count += 1
        elif dom == "calendar" and st_low == "on":
            active_calendar_today = True
        elif dom == "binary_sensor" and st_low == "on":
            transit_alert_active = True

    is_dark = sun_state == "below_horizon" or (
        sun_state is None and (hour >= 18 or hour < 7)
    )
    is_rainy = weather_state in _RAIN_OR_STORM if weather_state else False
    is_cold = temperature is not None and temperature <= 2.0
    is_morning_window = 5 <= hour < 10
    is_commute_window = (not is_weekend) and ((5 <= hour < 10) or (16 <= hour < 19))
    is_night_window = hour >= 23 or hour < 5

    if transit_alert_active:
        phase = "commute_alert"
    elif is_night_window:
        phase = "night"
    elif is_dark:
        phase = "evening_dark"
    elif is_rainy:
        phase = "rainy_home"
    elif (not is_weekend) and is_morning_window:
        phase = "morning_weekday"
    elif is_weekend:
        phase = "weekend_relax"
    else:
        phase = "day_bright"

    show_lights = is_dark or lights_on_count > 0
    show_covers = (not is_dark) or open_covers_count > 0
    show_weather_forecast = is_rainy or is_cold or is_morning_window
    show_commute = transit_alert_active or is_commute_window
    show_weekend_agenda = is_weekend or active_calendar_today
    show_media = active_media_count > 0 or is_dark or is_weekend

    # Build ordered dashboard slot priority list
    slots: list[str] = []
    if transit_alert_active:
        slots.append("alerts")
    slots.append("briefing")
    if show_commute:
        slots.append("commute")
    if show_weather_forecast:
        slots.append("weather")
    if show_lights:
        slots.append("lights")
    if show_covers:
        slots.append("covers")
    if show_media:
        slots.append("media")
    if show_weekend_agenda:
        slots.append("agenda")
    if "weather" not in slots:
        slots.append("weather")
    slots.append("modes")

    top_habit_hours = list((habits or {}).get("top_hours") or [])[:3]
    top_habit_actions = list((habits or {}).get("top_actions") or [])[:5]

    return {
        "phase": phase,
        "layout_slots": slots,
        "show_lights": show_lights,
        "show_covers": show_covers,
        "show_weather_forecast": show_weather_forecast,
        "show_commute": show_commute,
        "show_weekend_agenda": show_weekend_agenda,
        "show_media": show_media,
        "lights_on_count": lights_on_count,
        "open_covers_count": open_covers_count,
        "active_media_count": active_media_count,
        "weather_state": weather_state,
        "temperature": temperature,
        "is_dark": is_dark,
        "is_weekend": is_weekend,
        "transit_alert_active": transit_alert_active,
        "top_habit_hours": top_habit_hours,
        "top_habit_actions": top_habit_actions,
    }

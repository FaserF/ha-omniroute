"""Sensors for OmniRoute integration."""

from __future__ import annotations

import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from homeassistant.components.sensor import (
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.restore_state import RestoreEntity
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import (
    DATA_BRIEFING_SENSOR,
    DATA_COORDINATOR,
    DATA_SUGGESTIONS_SENSOR,
    DOMAIN,
)
from .context_engine import compute_context_phase
from .coordinator import OmniRouteDataUpdateCoordinator
from .helpers import get_device_info


def _as_dict(value: Any) -> dict[str, Any]:
    """Return value if it is a dict, else an empty dict."""
    return value if isinstance(value, dict) else {}


def _safe_float(value: Any, default: float = 0.0) -> float:
    """Safely coerce numeric values without raising on None/non-numeric strings."""
    if value is None or value == "":
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        return default


@dataclass(frozen=True, kw_only=True)
class OmniRouteSensorEntityDescription(SensorEntityDescription):
    """Describes an OmniRoute sensor entity."""

    value_fn: Callable[[dict[str, Any]], Any]
    extra_fn: Callable[[dict[str, Any]], dict[str, Any]] | None = None


SENSOR_DESCRIPTIONS: tuple[OmniRouteSensorEntityDescription, ...] = (
    OmniRouteSensorEntityDescription(
        key="status",
        name="Gateway Status",
        translation_key="status",
        icon="mdi:check-network",
        entity_registry_enabled_default=False,
        value_fn=lambda data: data.get("status", "unknown"),
    ),
    OmniRouteSensorEntityDescription(
        key="latency_ms",
        name="Gateway Response Time",
        translation_key="latency_ms",
        icon="mdi:timer-outline",
        native_unit_of_measurement="ms",
        state_class=SensorStateClass.MEASUREMENT,
        value_fn=lambda data: data.get("latency_ms"),
    ),
    OmniRouteSensorEntityDescription(
        key="active_cascades",
        name="Active Cascades",
        translation_key="active_cascades",
        icon="mdi:transit-connection-variant",
        value_fn=lambda data: len(data.get("active_cascades") or []),
        extra_fn=lambda data: {
            "active_cascades": data.get("active_cascades") or [],
            "cascade_status": _as_dict(data.get("cascade_status")),
        },
    ),
    OmniRouteSensorEntityDescription(
        key="models_count",
        name="Available Models",
        translation_key="models_count",
        icon="mdi:robot",
        state_class=SensorStateClass.TOTAL,
        value_fn=lambda data: data.get("models_count", 0),
        extra_fn=lambda data: {
            "total_models": data.get("models_count", 0),
            "sample_models": (data.get("models") or [])[:20],
        },
    ),
    OmniRouteSensorEntityDescription(
        key="quota_health",
        name="Quota Health",
        translation_key="quota_health",
        icon="mdi:credit-card-check",
        entity_registry_enabled_default=False,
        value_fn=lambda data: _as_dict(data.get("quotas")).get("status", "optimal"),
        extra_fn=lambda data: {
            "quotas": _as_dict(data.get("quotas")),
            "providers": _as_dict(data.get("providers")),
        },
    ),
    OmniRouteSensorEntityDescription(
        key="daily_tokens",
        name="Daily Tokens Consumed",
        translation_key="daily_tokens",
        icon="mdi:counter",
        state_class=SensorStateClass.TOTAL_INCREASING,
        value_fn=lambda data: (
            data.get("daily_tokens")
            if data.get("daily_tokens") is not None
            else (
                _as_dict(data.get("analytics")).get("total_tokens")
                or _as_dict(data.get("quotas")).get("total_tokens", 0)
            )
        ),
        extra_fn=lambda data: _as_dict(data.get("analytics")),
    ),
    OmniRouteSensorEntityDescription(
        key="daily_cost",
        name="Daily Estimated Cost",
        translation_key="daily_cost",
        icon="mdi:currency-usd",
        native_unit_of_measurement="USD",
        state_class=SensorStateClass.TOTAL,
        value_fn=lambda data: round(
            _safe_float(
                data.get("daily_cost")
                if data.get("daily_cost") is not None
                else _as_dict(data.get("analytics")).get("cost_usd", 0.0)
            ),
            4,
        ),
    ),
    OmniRouteSensorEntityDescription(
        key="quota_reset",
        name="Quota Reset Countdown",
        translation_key="quota_reset",
        icon="mdi:clock-fast",
        value_fn=lambda data: str(
            data.get("quota_reset")
            or _as_dict(data.get("quotas")).get("next_reset")
            or "Optimal"
        ),
    ),
)


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up OmniRoute sensors from config entry."""
    data = hass.data[DOMAIN][entry.entry_id]
    coordinator: OmniRouteDataUpdateCoordinator = data[DATA_COORDINATOR]

    entities: list[SensorEntity] = [
        OmniRouteSensor(coordinator, entry, description)
        for description in SENSOR_DESCRIPTIONS
    ]
    sugg_sensor = OmniRouteAutomationSuggestionsSensor(coordinator, entry)
    entities.append(sugg_sensor)
    data[DATA_SUGGESTIONS_SENSOR] = sugg_sensor
    briefing_sensor = OmniRouteHomeBriefingSensor(coordinator, entry)
    entities.append(briefing_sensor)
    data[DATA_BRIEFING_SENSOR] = briefing_sensor
    entities.append(OmniRouteContextPhaseSensor(coordinator, entry))
    async_add_entities(entities)


class OmniRouteSensor(CoordinatorEntity[OmniRouteDataUpdateCoordinator], SensorEntity):
    """Representation of an OmniRoute sensor."""

    entity_description: OmniRouteSensorEntityDescription
    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: OmniRouteDataUpdateCoordinator,
        entry: ConfigEntry,
        description: OmniRouteSensorEntityDescription,
    ) -> None:
        """Initialize the sensor."""
        super().__init__(coordinator)
        self.entity_description = description
        self.entry = entry
        self._attr_unique_id = f"{entry.entry_id}_{description.key}"
        sw_version = None
        if coordinator.data:
            sw_version = coordinator.data.get("version")
        self._attr_device_info = get_device_info(entry, sw_version)

    @property
    def native_value(self) -> Any:
        """Return native value of the sensor."""
        if not self.coordinator.data:
            return None
        return self.entity_description.value_fn(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return entity specific state attributes."""
        if not self.coordinator.data or not self.entity_description.extra_fn:
            return None
        attrs = self.entity_description.extra_fn(self.coordinator.data)
        if not attrs:
            return None
        return {k: v for k, v in attrs.items() if v is not None}


class OmniRouteAutomationSuggestionsSensor(
    CoordinatorEntity[OmniRouteDataUpdateCoordinator], SensorEntity
):
    """Sensor exposing the latest AI-generated automation suggestions."""

    _attr_has_entity_name = True
    _attr_name = "AI Automation Suggestions"
    _attr_translation_key = "automation_suggestions"
    _attr_icon = "mdi:robot-happy-outline"

    def __init__(
        self,
        coordinator: OmniRouteDataUpdateCoordinator,
        entry: ConfigEntry,
    ) -> None:
        """Initialize suggestions sensor."""
        super().__init__(coordinator)
        self.entry = entry
        self._attr_unique_id = f"{entry.entry_id}_automation_suggestions"
        sw_version = coordinator.data.get("version") if coordinator.data else None
        self._attr_device_info = get_device_info(entry, sw_version)
        self._state = "No Suggestions"
        self._attributes: dict[str, Any] = {
            "entities_processed_count": 0,
        }

    @property
    def native_value(self) -> str:
        """Return state of sensor."""
        return self._state

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return suggestions attributes."""
        return {k: v for k, v in self._attributes.items() if v is not None}

    def set_suggestion(
        self,
        description: str,
        yaml_block: str,
        model: str,
        entities_processed_count: int,
    ) -> None:
        """Update suggestion content and state."""
        self._state = "Suggestions Available"
        self._attributes = {
            "description": description,
            "yaml_block": yaml_block,
            "last_update": datetime.now(UTC).isoformat(),
            "entities_processed_count": entities_processed_count,
            "model": model,
        }
        self.async_write_ha_state()


class OmniRouteHomeBriefingSensor(
    CoordinatorEntity[OmniRouteDataUpdateCoordinator], RestoreEntity, SensorEntity
):
    """Sensor exposing the latest AI-generated Home Briefing, actions & anomalies."""

    _attr_has_entity_name = True
    _attr_name = "Home Briefing"
    _attr_translation_key = "home_briefing"
    _attr_icon = "mdi:sparkles"

    def __init__(
        self,
        coordinator: OmniRouteDataUpdateCoordinator,
        entry: ConfigEntry,
    ) -> None:
        """Initialize Home Briefing sensor."""
        super().__init__(coordinator)
        self.entry = entry
        self._attr_unique_id = f"{entry.entry_id}_home_briefing"
        sw_version = coordinator.data.get("version") if coordinator.data else None
        self._attr_device_info = get_device_info(entry, sw_version)
        self._state = "Ready"
        self._attributes: dict[str, Any] = {
            "priority": "ok",
            "suggested_actions": [],
            "anomalies": [],
            "entities_processed_count": 0,
        }

    async def async_added_to_hass(self) -> None:
        """Restore latest briefing across HA restarts without calling the LLM."""
        await super().async_added_to_hass()
        last_state = await self.async_get_last_state()
        if last_state and last_state.state not in ("unknown", "unavailable", ""):
            self._state = last_state.state
            self._attributes = {
                k: v
                for k, v in dict(last_state.attributes).items()
                if k not in ("friendly_name", "icon")
            }

    @property
    def native_value(self) -> str:
        """Return briefing headline."""
        return self._state

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return briefing attributes."""
        return {k: v for k, v in self._attributes.items() if v is not None}

    def set_briefing(self, briefing: dict[str, Any]) -> None:
        """Update briefing content and write HA state."""
        self._state = str(briefing.get("headline") or "Ready")
        self._attributes = {
            "summary": briefing.get("summary", ""),
            "priority": briefing.get("priority", "info"),
            "suggested_actions": briefing.get("suggested_actions", []),
            "anomalies": briefing.get("anomalies", []),
            "generated_at": briefing.get("generated_at"),
            "model": briefing.get("model"),
            "language": briefing.get("language"),
            "context_hash": briefing.get("context_hash"),
            "cached": bool(briefing.get("cached", False)),
            "entities_processed_count": briefing.get("entities_processed_count", 0),
            "offline_count": briefing.get("offline_count", 0),
        }
        self.async_write_ha_state()


_CONTEXT_CACHE_TTL_S = 10.0


class OmniRouteContextPhaseSensor(
    CoordinatorEntity[OmniRouteDataUpdateCoordinator], SensorEntity
):
    """Deterministic zero-token sensor exposing current home context phase & layout slots."""

    _attr_has_entity_name = True
    _attr_name = "Home Context Phase"
    _attr_translation_key = "context_phase"
    _attr_icon = "mdi:home-analytics"

    def __init__(
        self,
        coordinator: OmniRouteDataUpdateCoordinator,
        entry: ConfigEntry,
    ) -> None:
        """Initialize context phase sensor."""
        super().__init__(coordinator)
        self.entry = entry
        self._attr_unique_id = f"{entry.entry_id}_context_phase"
        sw_version = coordinator.data.get("version") if coordinator.data else None
        self._attr_device_info = get_device_info(entry, sw_version)
        self._cached_phase: dict[str, Any] | None = None
        self._cached_monotonic: float = 0.0

    def _compute(self, *, force: bool = False) -> dict[str, Any]:
        hass = self.hass or getattr(self.coordinator, "hass", None)
        if hass is None:
            return {"phase": "unknown", "layout_slots": []}
        now_mono = time.monotonic()
        if (
            not force
            and self._cached_phase is not None
            and (now_mono - self._cached_monotonic) < _CONTEXT_CACHE_TTL_S
        ):
            return self._cached_phase
        self._cached_phase = compute_context_phase(hass)
        self._cached_monotonic = now_mono
        return self._cached_phase

    def _handle_coordinator_update(self) -> None:
        """Refresh cached context phase once per coordinator update."""
        self._compute(force=True)
        parent = getattr(super(), "_handle_coordinator_update", None)
        if callable(parent):
            parent()
        else:
            self.async_write_ha_state()

    @property
    def native_value(self) -> str:
        """Return current context phase identifier."""
        return str(self._compute().get("phase") or "unknown")

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return boolean visibility flags and ordered layout slots."""
        data = self._compute()
        return {k: v for k, v in data.items() if k != "phase"}

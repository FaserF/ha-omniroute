"""Pytest configuration and fixtures for the OmniRoute integration tests."""

import sys
import types
from pathlib import Path
from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

TESTS_DIR = str(Path(__file__).resolve().parent)
if TESTS_DIR not in sys.path:
    sys.path.insert(0, TESTS_DIR)

from ha_mock_components import register_component_mocks
from ha_mock_helpers import (
    MockCoordinatorEntity,
    MockDataUpdateCoordinator,
    MockEntity,
    MockEntityDescription,
    mock_submodule,
)

# Setup homeassistant mock structure
mock_submodule("homeassistant.const")
mock_submodule("homeassistant.core")
mock_submodule("homeassistant.exceptions")
mock_submodule("homeassistant.data_entry_flow")
mock_submodule("homeassistant.config_entries")
mock_submodule("homeassistant.helpers.update_coordinator")
mock_submodule("homeassistant.helpers.entity")
mock_submodule("homeassistant.helpers.entity_platform")
mock_submodule("homeassistant.helpers.aiohttp_client")
mock_submodule("homeassistant.helpers.config_validation")
mock_submodule("homeassistant.helpers.template")
mock_submodule("homeassistant.helpers.selector")
mock_submodule("homeassistant.helpers.llm")
mock_submodule("homeassistant.helpers.storage")
mock_submodule("homeassistant.helpers.restore_entity")
mock_submodule("homeassistant.helpers.restore_state")
mock_submodule("homeassistant.components.http")
mock_submodule("faserf_ha_templates")
mock_submodule("faserf_ha_templates.panel_loader")
mock_submodule("faserf_ha_templates.config_flow_base")
sys.modules[
    "faserf_ha_templates.panel_loader"
].async_setup_ha_panel_frontend = AsyncMock(return_value=lambda: None)


class MockStore:
    """Lightweight Store mock for unit tests."""

    def __class_getitem__(cls, _):
        return cls

    def __init__(self, hass: Any, version: int, key: str) -> None:
        self.hass = hass
        self.version = version
        self.key = key
        self._data: Any = None

    async def async_load(self) -> Any:
        return self._data

    async def async_save(self, data: Any) -> None:
        self._data = data


class MockRestoreEntity:
    """Lightweight RestoreEntity mixin mock for unit tests."""

    async def async_get_last_state(self) -> Any:
        return None


class MockHomeAssistantView:
    """Lightweight HomeAssistantView mock for unit tests."""

    url: str = ""
    name: str = ""
    requires_auth: bool = True


sys.modules["homeassistant.helpers.storage"].Store = MockStore
sys.modules["homeassistant.helpers.restore_entity"].RestoreEntity = MockRestoreEntity
sys.modules["homeassistant.helpers.restore_state"].RestoreEntity = MockRestoreEntity
sys.modules["homeassistant.components.http"].HomeAssistantView = MockHomeAssistantView
mock_submodule("homeassistant.components.sensor")
mock_submodule("homeassistant.components.binary_sensor")
mock_submodule("homeassistant.components.button")
mock_submodule("homeassistant.components.select")
mock_submodule("homeassistant.components.switch")
mock_submodule("homeassistant.components.image")
mock_submodule("homeassistant.components.camera")
mock_submodule("homeassistant.components.diagnostics")
mock_submodule("homeassistant.components.conversation")
mock_submodule("homeassistant.components.ai_task")
mock_submodule("homeassistant.components.stt")
mock_submodule("homeassistant.components.tts")
mock_submodule("homeassistant.helpers.device_registry")
mock_submodule("homeassistant.helpers.entity_registry")

# Assign standard attributes
ha_const: Any = sys.modules["homeassistant.const"]
ha_const.Platform = types.SimpleNamespace(
    CONVERSATION="conversation",
    SENSOR="sensor",
    TTS="tts",
    STT="stt",
    BINARY_SENSOR="binary_sensor",
    BUTTON="button",
    SELECT="select",
    SWITCH="switch",
    IMAGE="image",
    UPDATE="update",
)
ha_const.CONF_NAME = "name"
ha_const.EntityCategory = types.SimpleNamespace(
    DIAGNOSTIC="diagnostic",
    CONFIG="config",
)
ha_const.MATCH_ALL = "*"

ha_core: Any = sys.modules["homeassistant.core"]
ha_core.HomeAssistant = MagicMock
ha_core.ServiceCall = MagicMock
ha_core.SupportsResponse = types.SimpleNamespace(
    NONE="none",
    OPTIONAL="optional",
    ONLY="only",
)
ha_core.callback = lambda fn: fn

ha_exc: Any = sys.modules["homeassistant.exceptions"]


class MockHomeAssistantError(Exception):
    pass


ha_exc.HomeAssistantError = MockHomeAssistantError


class MockUpdateFailed(MockHomeAssistantError):
    pass


coord_module: Any = sys.modules["homeassistant.helpers.update_coordinator"]
coord_module.DataUpdateCoordinator = MockDataUpdateCoordinator
coord_module.CoordinatorEntity = MockCoordinatorEntity
coord_module.UpdateFailed = MockUpdateFailed
coord_module.UpdateFailedUnreachable = MockUpdateFailed

entity_module: Any = sys.modules["homeassistant.helpers.entity"]
entity_module.Entity = MockEntity

sensor_module: Any = sys.modules["homeassistant.components.sensor"]


class MockSensorEntity(MockEntity):
    _attr_native_value: Any = None
    _attr_native_unit_of_measurement: str | None = None
    _attr_state_class: Any = None
    _attr_device_class: Any = None

    @property
    def native_value(self) -> Any:
        return self._attr_native_value


sensor_module.SensorEntity = MockSensorEntity
sensor_module.SensorEntityDescription = MockEntityDescription
sensor_module.SensorStateClass = types.SimpleNamespace(
    MEASUREMENT="measurement",
    TOTAL="total",
    TOTAL_INCREASING="total_increasing",
)
sensor_module.SensorDeviceClass = types.SimpleNamespace(
    DURATION="duration",
    DATA_SIZE="data_size",
)

# Binary Sensor module
bs_module: Any = sys.modules["homeassistant.components.binary_sensor"]


class MockBinarySensorEntity(MockEntity):
    _attr_is_on: bool = False

    @property
    def is_on(self) -> bool:
        return self._attr_is_on


bs_module.BinarySensorEntity = MockBinarySensorEntity
bs_module.BinarySensorEntityDescription = MockEntityDescription
bs_module.BinarySensorDeviceClass = types.SimpleNamespace(
    CONNECTIVITY="connectivity",
    PROBLEM="problem",
    RUNNING="running",
)

# Button module
btn_module: Any = sys.modules["homeassistant.components.button"]


class MockButtonEntity(MockEntity):
    async def async_press(self) -> None:
        pass


btn_module.ButtonEntity = MockButtonEntity
btn_module.ButtonEntityDescription = MockEntityDescription
btn_module.ButtonDeviceClass = types.SimpleNamespace(
    RESTART="restart",
    UPDATE="update",
)

# Select module
select_module: Any = sys.modules["homeassistant.components.select"]


class MockSelectEntity(MockEntity):
    _attr_current_option: str | None = None
    _attr_options: list[str] = []

    @property
    def current_option(self) -> str | None:
        return self._attr_current_option

    @property
    def options(self) -> list[str]:
        return self._attr_options

    async def async_select_option(self, option: str) -> None:
        self._attr_current_option = option


select_module.SelectEntity = MockSelectEntity
select_module.SelectEntityDescription = MockEntityDescription

# Switch module
switch_module: Any = sys.modules["homeassistant.components.switch"]


class MockSwitchEntity(MockEntity):
    _attr_is_on: bool = False

    @property
    def is_on(self) -> bool:
        return self._attr_is_on

    async def async_turn_on(self, **kwargs: Any) -> None:
        self._attr_is_on = True

    async def async_turn_off(self, **kwargs: Any) -> None:
        self._attr_is_on = False


switch_module.SwitchEntity = MockSwitchEntity
switch_module.SwitchEntityDescription = MockEntityDescription

# Image module
image_module: Any = sys.modules["homeassistant.components.image"]


class MockImageEntity(MockEntity):
    def __init__(self, hass: Any) -> None:
        self.hass = hass


image_module.ImageEntity = MockImageEntity


# Diagnostics module
diag_module: Any = sys.modules["homeassistant.components.diagnostics"]


def mock_async_redact_data(data: dict[str, Any], to_redact: Any) -> dict[str, Any]:
    redacted = dict(data)
    for k in data:
        if k in to_redact:
            redacted[k] = "**REDACTED**"
    return redacted


diag_module.async_redact_data = mock_async_redact_data

# Device Registry and Entity Registry
dr_module: Any = sys.modules["homeassistant.helpers.device_registry"]


class MockDeviceInfo(dict):
    def __init__(self, **kwargs: Any) -> None:
        super().__init__(**kwargs)
        for k, v in kwargs.items():
            setattr(self, k, v)


dr_module.DeviceInfo = MockDeviceInfo
mock_dev_reg = MagicMock()
mock_dev_reg.devices = {}
mock_dev_entry = MagicMock()
mock_dev_entry.id = "dev_123"
mock_dev_entry.name = "OmniRoute Gateway"
mock_dev_entry.identifiers = {("omniroute", "test_omniroute_entry")}
mock_dev_entry.manufacturer = "OmniRoute"
mock_dev_entry.model = "AI Gateway & Router"
mock_dev_entry.sw_version = "0.1.0"
mock_dev_entry.configuration_url = "http://omniroute:20128/v1"
dr_module.async_get = MagicMock(return_value=mock_dev_reg)
dr_module.async_entries_for_config_entry = MagicMock(return_value=[mock_dev_entry])

er_module: Any = sys.modules["homeassistant.helpers.entity_registry"]
mock_ent_reg = MagicMock()
mock_ent_entry = MagicMock()
mock_ent_entry.entity_id = "sensor.omniroute_gateway_response_time"
mock_ent_entry.domain = "sensor"
mock_ent_entry.platform = "omniroute"
mock_ent_entry.unique_id = "test_omniroute_entry_latency_ms"
mock_ent_entry.disabled = False
mock_ent_entry.disabled_by = None
mock_ent_entry.entity_category = None
er_module.async_get = MagicMock(return_value=mock_ent_reg)
er_module.async_entries_for_config_entry = MagicMock(return_value=[mock_ent_entry])


register_component_mocks()

@pytest.fixture
def hass() -> MagicMock:
    """Mock Home Assistant core fixture."""
    mock = MagicMock()
    mock.data = {}
    mock.services = MagicMock()
    mock.services.has_service = MagicMock(return_value=False)
    mock.services.async_register = MagicMock()
    mock.services.async_call = AsyncMock()
    mock.config_entries = MagicMock()
    mock.config_entries.async_entries = MagicMock(return_value=[])
    mock.config_entries.async_forward_entry_setups = AsyncMock(return_value=True)
    mock.config_entries.async_unload_platforms = AsyncMock(return_value=True)
    mock.config_entries.async_reload = AsyncMock(return_value=True)

    def mock_update_entry(
        entry: Any, *, options: Any = None, data: Any = None, **kwargs: Any
    ) -> bool:
        if options is not None:
            entry.options = dict(options)
        if data is not None:
            entry.data = dict(data)
        return True

    mock.config_entries.async_update_entry = MagicMock(side_effect=mock_update_entry)
    return mock


@pytest.fixture
def mock_config_entry() -> MagicMock:
    """Mock ConfigEntry."""
    entry = MagicMock()
    entry.entry_id = "test_omniroute_entry"
    entry.version = "1.0.0"
    entry.title = "OmniRoute"
    entry.data = {
        "api_url": "http://omniroute:20128/v1",
        "api_key": "test-key-123",
    }
    entry.options = {
        "chat_model": "chat-cascade",
        "prompt": "You are a helpful assistant.",
        "temperature": 0.7,
        "top_p": 1.0,
        "max_tokens": 1000,
        "ai_task_model": "coding-cascade",
        "ai_task_prompt": "You are an AI task specialist.",
        "ai_task_temperature": 0.2,
        "ai_task_max_tokens": 2048,
        "token_compression": True,
        "tts_voice": "Puck",
    }
    entry.async_on_unload = MagicMock()
    entry.add_update_listener = MagicMock()
    return entry


@pytest.fixture
def expected_lingering_timers() -> bool:
    """Fixture to indicate if timers are expected to linger."""
    return True

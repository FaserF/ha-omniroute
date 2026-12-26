"""Pytest configuration and fixtures for the OmniRoute integration tests."""

import sys
import types
from dataclasses import dataclass
from typing import Any
from unittest.mock import AsyncMock, MagicMock

if sys.platform == "win32":
    if "fcntl" not in sys.modules:
        fcntl_mock: Any = types.ModuleType("fcntl")
        fcntl_mock.LOCK_EX = 2
        fcntl_mock.LOCK_NB = 4
        fcntl_mock.LOCK_SH = 1
        fcntl_mock.LOCK_UN = 8
        fcntl_mock.flock = MagicMock()
        sys.modules["fcntl"] = fcntl_mock

    if "resource" not in sys.modules:
        resource_mock: Any = types.ModuleType("resource")
        resource_mock.RLIMIT_NOFILE = 7
        resource_mock.getrlimit = MagicMock(return_value=(1024, 2048))
        resource_mock.setrlimit = MagicMock()
        sys.modules["resource"] = resource_mock

if "voluptuous" not in sys.modules:
    vol_mock = MagicMock()
    vol_mock.Schema = lambda schema, *args, **kwargs: schema
    vol_mock.Required = lambda key, *args, **kwargs: key
    vol_mock.Optional = lambda key, *args, **kwargs: key
    vol_mock.Coerce = lambda typ: typ
    vol_mock.In = lambda items: items
    sys.modules["voluptuous"] = vol_mock

import pytest


def mock_submodule(name: str) -> None:
    """Recursively mock submodules to ensure they are available in sys.modules."""
    parts = name.split(".")
    for i in range(1, len(parts) + 1):
        full_name = ".".join(parts[:i])
        if full_name not in sys.modules:
            mock = MagicMock()
            mock.__path__ = []
            sys.modules[full_name] = mock
            if i > 1:
                parent_name = ".".join(parts[: i - 1])
                setattr(sys.modules[parent_name], parts[i - 1], mock)
        elif not hasattr(sys.modules[full_name], "__path__"):
            sys.modules[full_name].__path__ = []


@dataclass(frozen=True, kw_only=True)
class MockEntityDescription:
    """Base class for mocked entity descriptions."""

    key: str
    name: str | None = None
    icon: str | None = None
    entity_registry_enabled_default: bool = True
    entity_category: Any = None
    translation_key: str | None = None
    has_entity_name: bool = False
    device_class: Any = None
    native_unit_of_measurement: str | None = None
    state_class: Any = None
    options: list[str] | None = None


class MockEntity:
    """Base class for mocked Home Assistant entities."""

    _attr_has_entity_name: bool = False
    _attr_name: str | None = None
    _attr_unique_id: str | None = None
    _attr_device_info: dict[str, Any] | None = None
    _attr_extra_state_attributes: dict[str, Any] | None = None
    _attr_icon: str | None = None
    entity_description: Any = None
    hass: Any = None

    @property
    def name(self) -> str | None:
        if self._attr_name is not None:
            return self._attr_name
        if hasattr(self, "entity_description") and self.entity_description:
            return getattr(self.entity_description, "name", None)
        return None

    @property
    def unique_id(self) -> str | None:
        return self._attr_unique_id

    @property
    def device_info(self) -> dict[str, Any] | None:
        return self._attr_device_info

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        return self._attr_extra_state_attributes

    def async_write_ha_state(self) -> None:
        pass


class MockCoordinatorEntity(MockEntity):
    """Base class for coordinator entities."""

    @classmethod
    def __class_getitem__(cls, _):
        return cls

    def __init__(self, coordinator: Any) -> None:
        self.coordinator = coordinator
        self.hass = getattr(coordinator, "hass", None)

    @property
    def available(self) -> bool:
        if self.coordinator and hasattr(self.coordinator, "last_update_success"):
            return self.coordinator.last_update_success
        return True


class MockDataUpdateCoordinator:
    """Mock DataUpdateCoordinator."""

    @classmethod
    def __class_getitem__(cls, _):
        return cls

    def __init__(
        self,
        hass: Any,
        logger: Any,
        *,
        name: str,
        update_interval: Any = None,
        update_method: Any = None,
    ) -> None:
        self.hass = hass
        self.logger = logger
        self.name = name
        self.update_interval = update_interval
        self.update_method = update_method
        self.data: Any = None
        self.last_update_success = True
        self._listeners: list[Any] = []

    def async_add_listener(self, update_callback: Any, context: Any = None) -> Any:
        self._listeners.append(update_callback)
        return lambda: self._listeners.remove(update_callback)

    async def async_refresh(self) -> None:
        if hasattr(self, "_async_update_data"):
            self.data = await self._async_update_data()

    async def async_config_entry_first_refresh(self) -> None:
        await self.async_refresh()


class MockConfigFlow:
    """Mock ConfigFlow."""

    _domain: str | None = None

    def __init_subclass__(cls, domain: str | None = None, **kwargs: Any) -> None:
        super().__init_subclass__(**kwargs)
        cls._domain = domain

    def __init__(self) -> None:
        self.hass: Any = None
        self._unique_id: str | None = None

    async def async_set_unique_id(self, unique_id: str) -> None:
        self._unique_id = unique_id

    def _abort_if_unique_id_configured(self) -> None:
        pass

    def async_show_form(
        self,
        *,
        step_id: str,
        data_schema: Any = None,
        errors: dict[str, str] | None = None,
        description_placeholders: dict[str, str] | None = None,
        options: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        return {
            "type": "form",
            "step_id": step_id,
            "data_schema": data_schema,
            "errors": errors or {},
            "description_placeholders": description_placeholders or {},
        }

    def async_create_entry(
        self,
        *,
        title: str,
        data: dict[str, Any],
        options: dict[str, Any] | None = None,
        description: str | None = None,
        description_placeholders: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        return {
            "type": "create_entry",
            "title": title,
            "data": data,
            "options": options or {},
            "description": description,
            "description_placeholders": description_placeholders,
        }

    def async_abort(self, *, reason: str) -> dict[str, Any]:
        return {"type": "abort", "reason": reason}

    def async_update_reload_and_abort(
        self,
        entry: Any,
        *,
        data_updates: dict[str, Any] | None = None,
        reason: str = "reconfigure_successful",
    ) -> dict[str, Any]:
        if data_updates:
            entry.data = {**dict(entry.data), **data_updates}
        return {"type": "abort", "reason": reason}


class MockOptionsFlow:
    """Mock OptionsFlow."""

    def __init__(self) -> None:
        self._config_entry: Any = None
        self.hass: Any = None

    @property
    def config_entry(self) -> Any:
        """Return the config entry assigned by the flow manager."""
        return self._config_entry

    def async_show_form(
        self,
        *,
        step_id: str,
        data_schema: Any = None,
        errors: dict[str, str] | None = None,
    ) -> dict[str, Any]:
        return {
            "type": "form",
            "step_id": step_id,
            "data_schema": data_schema,
            "errors": errors or {},
        }

    def async_create_entry(
        self, *, title: str = "", data: dict[str, Any]
    ) -> dict[str, Any]:
        return {"type": "create_entry", "title": title, "data": data}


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

# Conversation module
conv_module: Any = sys.modules["homeassistant.components.conversation"]


class MockConversationEntity(MockEntity):
    _attr_supported_features = 1


conv_module.ConversationEntity = MockConversationEntity
conv_module.ConversationEntityFeature = types.SimpleNamespace(CONTROL=1)
conv_module.MATCH_ALL = "*"
conv_module.ChatLog = MagicMock


# AI Task module
ai_task_module: Any = sys.modules["homeassistant.components.ai_task"]


class MockAITaskEntity(MockEntity):
    """Mock Home Assistant AITaskEntity."""

    _attr_supported_features: int = 0

    @property
    def state(self) -> str | None:
        return getattr(self, "_AITaskEntity__last_activity", None)


@dataclass
class MockGenDataTaskResult:
    conversation_id: str
    data: Any


@dataclass
class MockGenImageTaskResult:
    image_data: bytes
    conversation_id: str
    mime_type: str
    width: int | None = None
    height: int | None = None
    model: str | None = None
    revised_prompt: str | None = None


ai_task_module.AITaskEntity = MockAITaskEntity
ai_task_module.AITaskEntityFeature = types.SimpleNamespace(
    GENERATE_DATA=1,
    GENERATE_IMAGE=2,
    SUPPORT_ATTACHMENTS=4,
)
ai_task_module.GenDataTask = MagicMock
ai_task_module.GenDataTaskResult = MockGenDataTaskResult
ai_task_module.GenImageTask = MagicMock
ai_task_module.GenImageTaskResult = MockGenImageTaskResult


@dataclass
class MockConversationInput:
    text: str
    context: Any = None
    conversation_id: str | None = None
    device_id: str | None = None
    language: str = "en"
    agent_id: str | None = None


conv_module.ConversationInput = MockConversationInput


@dataclass
class MockConversationResult:
    response: Any
    conversation_id: str | None = None


conv_module.ConversationResult = MockConversationResult


@dataclass
class MockLLMContext:
    """Mirror the Home Assistant 2026.11 LLMContext signature."""

    platform: str
    context: Any
    language: str | None = None
    assistant: str | None = None
    device_id: str | None = None
    agent_id: str | None = None


llm_module: Any = sys.modules["homeassistant.helpers.llm"]
llm_module.LLMContext = MockLLMContext
llm_module.LLM_API_ASSIST = "assist"


@dataclass
class MockToolResult:
    """Mirror Home Assistant's non-JSON-serializable ToolResult object."""

    data: dict[str, Any]
    error: bool = False


llm_module.ToolResult = MockToolResult


class MockIntentResponse:
    def __init__(self, language: str = "en") -> None:
        self.language = language
        self.speech: str | None = None

    def async_set_speech(self, speech: str) -> None:
        self.speech = speech


conv_module.intent = types.SimpleNamespace(IntentResponse=MockIntentResponse)


# STT module
stt_module: Any = sys.modules["homeassistant.components.stt"]


class MockSpeechToTextEntity(MockEntity):
    """Mock STT entity."""


stt_module.SpeechToTextEntity = MockSpeechToTextEntity
stt_module.SpeechMetadata = MagicMock


@dataclass
class MockSpeechResult:
    text: str | None
    result: Any


stt_module.SpeechResult = MockSpeechResult
stt_module.SpeechResultState = types.SimpleNamespace(SUCCESS="success", ERROR="error")
stt_module.AudioBitRates = types.SimpleNamespace(BITRATE_16=16, BITRATE_32=32)
stt_module.AudioChannels = types.SimpleNamespace(CHANNEL_MONO=1, CHANNEL_STEREO=2)
stt_module.AudioCodecs = types.SimpleNamespace(
    PCM="pcm", OPUS="opus", CODEC_PCM="pcm", CODEC_OPUS="opus"
)
stt_module.AudioFormats = types.SimpleNamespace(WAV="wav", OGG="ogg")
stt_module.AudioSampleRates = types.SimpleNamespace(
    SAMPLERATE_8000=8000,
    SAMPLERATE_16000=16000,
    SAMPLERATE_44100=44100,
    SAMPLERATE_48000=48000,
)

# TTS module
tts_module: Any = sys.modules["homeassistant.components.tts"]


class MockTextToSpeechEntity(MockEntity):
    """Mock TTS entity."""


tts_module.TextToSpeechEntity = MockTextToSpeechEntity
tts_module.TtsAudioType = Any

cfg_module: Any = sys.modules["homeassistant.config_entries"]
cfg_module.ConfigFlow = MockConfigFlow
cfg_module.OptionsFlow = MockOptionsFlow
cfg_module.ConfigEntry = MagicMock

tpl_module: Any = sys.modules["homeassistant.helpers.template"]


class MockTemplate:
    def __init__(self, template_str: str, hass: Any = None) -> None:
        self.template_str = template_str
        self.hass = hass

    def async_render(self, parse_result: bool = False) -> str:
        return self.template_str


tpl_module.Template = MockTemplate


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

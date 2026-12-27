"""Component-level Home Assistant mocks (conversation, AI task, STT/TTS, templates)."""

import sys
import types
from dataclasses import dataclass
from typing import Any
from unittest.mock import MagicMock

from ha_mock_helpers import MockConfigFlow, MockEntity, MockOptionsFlow


def register_component_mocks() -> None:
    """Register conversation, ai_task, llm, stt, tts, config, and template mocks."""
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

"""Constants for the OmniRoute integration."""

from __future__ import annotations

import logging
from typing import Final

from homeassistant.const import Platform

DOMAIN: Final = "omniroute"
LOGGER: Final = logging.getLogger(__package__)

DEFAULT_NAME: Final = "OmniRoute"
DEFAULT_API_URL: Final = "http://omniroute:20128/v1"
DEFAULT_MANUFACTURER: Final = "OmniRoute"
DEFAULT_MODEL: Final = "AI Gateway & Router"

DATA_COORDINATOR: Final = "coordinator"
DATA_CLIENT: Final = "client"

# Cascade definitions (dynamically populated from server combos)
DEFAULT_CASCADES: Final[list[str]] = []

# Configuration keys
CONF_API_URL: Final = "api_url"
CONF_API_KEY: Final = "api_key"

# Conversation options
CONF_CHAT_MODEL: Final = "chat_model"
CONF_PROMPT: Final = "prompt"
CONF_TEMPERATURE: Final = "temperature"
CONF_TOP_P: Final = "top_p"
CONF_MAX_TOKENS: Final = "max_tokens"
CONF_LLM_HASS_API: Final = "llm_hass_api"

# AI Task options
CONF_AI_TASK_MODEL: Final = "ai_task_model"
CONF_AI_TASK_PROMPT: Final = "ai_task_prompt"
CONF_AI_TASK_TEMPERATURE: Final = "ai_task_temperature"
CONF_AI_TASK_MAX_TOKENS: Final = "ai_task_max_tokens"
CONF_SCAN_INTERVAL: Final = "scan_interval"

# Default values
DEFAULT_SCAN_INTERVAL: Final = 180  # seconds (3 minutes)

# TTS options
CONF_TTS_MODEL: Final = "tts_model"
CONF_TTS_VOICE: Final = "tts_voice"
CONF_TTS_SPEED: Final = "tts_speed"
CONF_TTS_FORMAT: Final = "tts_format"

# STT options
CONF_STT_MODEL: Final = "stt_model"
CONF_STT_LANGUAGE: Final = "stt_language"
CONF_STT_FORMAT: Final = "stt_format"

# Default values
DEFAULT_CHAT_MODEL: Final = "auto/smart"
DEFAULT_AI_TASK_MODEL: Final = "auto/smart"
DEFAULT_FAST_MODEL: Final = "auto/system1-router"
DEFAULT_TTS_MODEL: Final = "tts-latest"
DEFAULT_TTS_VOICE: Final = "Puck"
DEFAULT_TTS_SPEED: Final = 1.0
DEFAULT_TTS_FORMAT: Final = "mp3"

DEFAULT_STT_MODEL: Final = "stt-latest"
DEFAULT_STT_LANGUAGE: Final = "en"
DEFAULT_STT_FORMAT: Final = "wav"

DEFAULT_TEMPERATURE: Final = 0.7
DEFAULT_TOP_P: Final = 1.0
DEFAULT_MAX_TOKENS: Final = 1000
DEFAULT_AI_TASK_TEMPERATURE: Final = 0.2
DEFAULT_AI_TASK_MAX_TOKENS: Final = 2048

DEFAULT_PROMPT: Final = (
    "You are a helpful voice assistant for Home Assistant. "
    "Answer concisely and use the provided tools to interact with devices."
)
DEFAULT_AI_TASK_PROMPT: Final = (
    "You are an AI task specialist for Home Assistant. "
    "Execute reasoning, process context and multimodal inputs, and return structured outputs."
)

CONF_TOKEN_COMPRESSION: Final = "token_compression"
DEFAULT_TOKEN_COMPRESSION: Final = True

# System 1 & 2 Dual-AI options (universally configurable, OmniRoute auto/* cascades)
CONF_DUAL_AI_ENABLED: Final = "dual_ai_enabled"
CONF_SYS1_MODEL: Final = "sys1_model"
CONF_SYS2_MODEL: Final = "sys2_model"
CONF_SYS1_PROMPT: Final = "sys1_prompt"
CONF_SYS2_PROMPT: Final = "sys2_prompt"
CONF_SYS1_TEMPERATURE: Final = "sys1_temperature"
CONF_SYS1_MAX_TOKENS: Final = "sys1_max_tokens"
CONF_SYS1_TIMEOUT: Final = "sys1_timeout"
CONF_DUAL_AI_EXPOSED_ONLY: Final = "dual_ai_exposed_only"
CONF_DUAL_AI_GRANULARITY: Final = "dual_ai_granularity"
CONF_DUAL_AI_MAX_CHOICES: Final = "dual_ai_max_choices"
CONF_DECISIONS_API_ENABLED: Final = "decisions_api_enabled"
CONF_DECISIONS_API_URL: Final = "decisions_api_url"
CONF_DECISIONS_API_KEY: Final = "decisions_api_key"

DEFAULT_DUAL_AI_ENABLED: Final = False
DEFAULT_SYS1_MODEL: Final = "auto/system1-router"
DEFAULT_SYS2_MODEL: Final = "auto/smart"
DEFAULT_SYS1_TEMPERATURE: Final = 0.0
DEFAULT_SYS1_MAX_TOKENS: Final = 120
DEFAULT_SYS1_TIMEOUT: Final = 15.0
DEFAULT_DUAL_AI_EXPOSED_ONLY: Final = True
DEFAULT_DUAL_AI_GRANULARITY: Final = "full"
DEFAULT_DUAL_AI_MAX_CHOICES: Final = 255
DEFAULT_DECISIONS_API_ENABLED: Final = True
DEFAULT_DECISIONS_API_URL: Final = ""
DEFAULT_DECISIONS_API_KEY: Final = ""

DEFAULT_SYS1_PROMPT: Final = (
    "You are a smart home router. The user is in '{room}' speaking via '{device}'. "
    "Pick the single most appropriate action from the choices to fulfill the command. "
    "If the user asks a general question or needs multi-step reasoning, select 'CHAT'."
)
DEFAULT_SYS2_PROMPT: Final = (
    "You are a helpful smart home AI. The current time is {time}. "
    "The user is in '{room}' speaking via '{device}'. "
    "If the user asked a question, answer concisely. "
    "If the user issued a device command, summarize the Action State into a natural, "
    "single-sentence spoken reply."
)

DEFAULT_TTS_VOICES: Final[list[str]] = [
    "Charon",
    "Puck",
    "Aoede",
    "Kore",
    "Fenrir",
    "Leda",
    "Orus",
    "Zephyr",
]

# Supported platforms
PLATFORM_AI_TASK: Final = "ai_task"
PLATFORMS: Final[list[Platform | str]] = [
    Platform.CONVERSATION,
    Platform.SENSOR,
    Platform.BINARY_SENSOR,
    Platform.BUTTON,
    Platform.TTS,
    Platform.STT,
    Platform.SELECT,
    Platform.SWITCH,
    Platform.IMAGE,
    Platform.UPDATE,
    PLATFORM_AI_TASK,
]

# Supported TTS Formats
SUPPORTED_TTS_FORMATS: Final[list[str]] = ["mp3", "opus", "aac", "flac", "wav"]

# Services
SERVICE_EXECUTE_AI_TASK: Final = "execute_ai_task"
SERVICE_GENERATE_IMAGE: Final = "generate_image"
SERVICE_REFRESH_MODELS: Final = "refresh_models"
SERVICE_ANALYZE_CAMERA: Final = "analyze_camera"
SERVICE_GENERATE_EMBEDDING: Final = "generate_embedding"
SERVICE_FLUSH_CACHE: Final = "flush_cache"
SERVICE_SUGGEST_AUTOMATIONS: Final = "suggest_automations"
SERVICE_GENERATE_HOME_BRIEFING: Final = "generate_home_briefing"
DATA_SUGGESTIONS_SENSOR: Final = "suggestions_sensor"
DATA_BRIEFING_SENSOR: Final = "briefing_sensor"
DATA_BRIEFING_MANAGER: Final = "briefing_manager"
EVENT_UI_OPENED: Final = "omniroute_ui_opened"

# Home Briefing & Smart Habit Learning options (freely configurable in Options Flow)
CONF_BRIEFING_ENABLED: Final = "briefing_enabled"
CONF_BRIEFING_MODE: Final = "briefing_mode"
CONF_BRIEFING_COOLDOWN_MINUTES: Final = "briefing_cooldown_minutes"
CONF_BRIEFING_MODEL: Final = "briefing_model"
CONF_BRIEFING_LANGUAGE: Final = "briefing_language"
CONF_BRIEFING_MAX_ENTITIES: Final = "briefing_max_entities"
CONF_BRIEFING_CUSTOM_FOCUS: Final = "briefing_custom_focus"
CONF_BRIEFING_HABIT_LEARNING: Final = "briefing_habit_learning"
CONF_BRIEFING_INCLUDE_DOMAINS: Final = "briefing_include_domains"
CONF_POSTGRES_URL: Final = "postgres_url"

DEFAULT_BRIEFING_ENABLED: Final = True
DEFAULT_BRIEFING_MODE: Final = "both"
DEFAULT_BRIEFING_COOLDOWN_MINUTES: Final = 30
DEFAULT_BRIEFING_MODEL: Final = "auto/fast"
DEFAULT_BRIEFING_LANGUAGE: Final = "auto"
DEFAULT_BRIEFING_MAX_ENTITIES: Final = 40
DEFAULT_BRIEFING_CUSTOM_FOCUS: Final = ""
DEFAULT_BRIEFING_HABIT_LEARNING: Final = True
DEFAULT_BRIEFING_INCLUDE_DOMAINS: Final[list[str]] = [
    "weather",
    "sun",
    "light",
    "cover",
    "climate",
    "person",
    "media_player",
    "vacuum",
    "binary_sensor",
    "sensor",
]
BRIEFING_MODES: Final[list[str]] = [
    "manual",
    "ui_open_cooldown",
    "smart_habit",
    "both",
]


# Max tool calling iterations in conversation agent
MAX_TOOL_ITERATIONS: Final = 10

# Attributes
ATTR_LATENCY_MS: Final = "latency_ms"
ATTR_ACTIVE_MODELS: Final = "active_models"
ATTR_TOTAL_MODELS: Final = "total_models"
ATTR_CASCADE_STATUS: Final = "cascade_status"
ATTR_PROMPT_TOKENS: Final = "prompt_tokens"
ATTR_COMPLETION_TOKENS: Final = "completion_tokens"
ATTR_TOTAL_TOKENS: Final = "total_tokens"

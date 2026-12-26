"""Options schema builder for the OmniRoute config flow."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import voluptuous as vol
from homeassistant.helpers import selector

from .const import (
    CONF_AI_TASK_MAX_TOKENS,
    CONF_AI_TASK_MODEL,
    CONF_AI_TASK_PROMPT,
    CONF_AI_TASK_TEMPERATURE,
    CONF_BRIEFING_COOLDOWN_MINUTES,
    CONF_BRIEFING_CUSTOM_FOCUS,
    CONF_BRIEFING_ENABLED,
    CONF_BRIEFING_HABIT_LEARNING,
    CONF_BRIEFING_INCLUDE_DOMAINS,
    CONF_BRIEFING_LANGUAGE,
    CONF_BRIEFING_MAX_ENTITIES,
    CONF_BRIEFING_MODE,
    CONF_BRIEFING_MODEL,
    CONF_CHAT_MODEL,
    CONF_DECISIONS_API_ENABLED,
    CONF_DECISIONS_API_KEY,
    CONF_DECISIONS_API_URL,
    CONF_DUAL_AI_ENABLED,
    CONF_DUAL_AI_EXPOSED_ONLY,
    CONF_DUAL_AI_GRANULARITY,
    CONF_DUAL_AI_MAX_CHOICES,
    CONF_LLM_HASS_API,
    CONF_MAX_TOKENS,
    CONF_POSTGRES_URL,
    CONF_PROMPT,
    CONF_SCAN_INTERVAL,
    CONF_SYS1_MAX_TOKENS,
    CONF_SYS1_MODEL,
    CONF_SYS1_PROMPT,
    CONF_SYS1_TEMPERATURE,
    CONF_SYS1_TIMEOUT,
    CONF_SYS2_MODEL,
    CONF_SYS2_PROMPT,
    CONF_TEMPERATURE,
    CONF_TOP_P,
    DEFAULT_AI_TASK_MAX_TOKENS,
    DEFAULT_AI_TASK_PROMPT,
    DEFAULT_AI_TASK_TEMPERATURE,
    DEFAULT_BRIEFING_COOLDOWN_MINUTES,
    DEFAULT_BRIEFING_CUSTOM_FOCUS,
    DEFAULT_BRIEFING_ENABLED,
    DEFAULT_BRIEFING_HABIT_LEARNING,
    DEFAULT_BRIEFING_INCLUDE_DOMAINS,
    DEFAULT_BRIEFING_LANGUAGE,
    DEFAULT_BRIEFING_MAX_ENTITIES,
    DEFAULT_BRIEFING_MODE,
    DEFAULT_BRIEFING_MODEL,
    DEFAULT_DECISIONS_API_ENABLED,
    DEFAULT_DECISIONS_API_KEY,
    DEFAULT_DECISIONS_API_URL,
    DEFAULT_DUAL_AI_ENABLED,
    DEFAULT_DUAL_AI_EXPOSED_ONLY,
    DEFAULT_DUAL_AI_GRANULARITY,
    DEFAULT_DUAL_AI_MAX_CHOICES,
    DEFAULT_MAX_TOKENS,
    DEFAULT_PROMPT,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_SYS1_MAX_TOKENS,
    DEFAULT_SYS1_MODEL,
    DEFAULT_SYS1_PROMPT,
    DEFAULT_SYS1_TEMPERATURE,
    DEFAULT_SYS1_TIMEOUT,
    DEFAULT_SYS2_MODEL,
    DEFAULT_SYS2_PROMPT,
    DEFAULT_TEMPERATURE,
    DEFAULT_TOP_P,
)

BRIEFING_DOMAINS = [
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
    "switch",
    "fan",
    "calendar",
    "todo",
    "lock",
    "alarm_control_panel",
]


def _model_dropdown(models: list[str]) -> selector.SelectSelector:
    """Return a dropdown selector allowing custom model aliases."""
    return selector.SelectSelector(
        selector.SelectSelectorConfig(
            options=models,
            custom_value=True,
            mode=selector.SelectSelectorMode.DROPDOWN,
        )
    )


def _slider(min_val: float, max_val: float, step: float) -> selector.NumberSelector:
    """Return a numeric slider selector."""
    return selector.NumberSelector(
        selector.NumberSelectorConfig(
            min=min_val,
            max=max_val,
            step=step,
            mode=selector.NumberSelectorMode.SLIDER,
        )
    )


def _box_number(
    min_val: float,
    max_val: float,
    step: float,
    unit: str | None = None,
) -> selector.NumberSelector:
    """Return a numeric box input selector."""
    kwargs: dict[str, Any] = {
        "min": min_val,
        "max": max_val,
        "step": step,
        "mode": selector.NumberSelectorMode.BOX,
    }
    if unit:
        kwargs["unit_of_measurement"] = unit
    return selector.NumberSelector(selector.NumberSelectorConfig(**kwargs))


def build_options_schema(
    current_options: Mapping[str, Any],
    models: list[str],
    hass_api_options: list[selector.SelectOptionDict],
) -> vol.Schema:
    """Build the OmniRoute options flow schema preserving all selectors."""
    default_chat = current_options.get(CONF_CHAT_MODEL) or DEFAULT_SYS2_MODEL
    default_ai_task = current_options.get(CONF_AI_TASK_MODEL) or DEFAULT_SYS2_MODEL
    default_sys1 = current_options.get(CONF_SYS1_MODEL) or DEFAULT_SYS1_MODEL
    default_sys2 = current_options.get(CONF_SYS2_MODEL) or default_chat

    return vol.Schema(
        {
            vol.Optional(CONF_CHAT_MODEL, default=default_chat): _model_dropdown(
                models
            ),
            vol.Optional(
                CONF_PROMPT,
                default=current_options.get(CONF_PROMPT, DEFAULT_PROMPT),
            ): selector.TemplateSelector(),
            vol.Optional(
                CONF_TEMPERATURE,
                default=current_options.get(CONF_TEMPERATURE, DEFAULT_TEMPERATURE),
            ): _slider(0.0, 2.0, 0.05),
            vol.Optional(
                CONF_TOP_P,
                default=current_options.get(CONF_TOP_P, DEFAULT_TOP_P),
            ): _slider(0.0, 1.0, 0.05),
            vol.Optional(
                CONF_MAX_TOKENS,
                default=current_options.get(CONF_MAX_TOKENS, DEFAULT_MAX_TOKENS),
            ): _box_number(1, 16384, 1),
            vol.Optional(CONF_AI_TASK_MODEL, default=default_ai_task): _model_dropdown(
                models
            ),
            vol.Optional(
                CONF_AI_TASK_PROMPT,
                default=current_options.get(
                    CONF_AI_TASK_PROMPT, DEFAULT_AI_TASK_PROMPT
                ),
            ): selector.TemplateSelector(),
            vol.Optional(
                CONF_AI_TASK_TEMPERATURE,
                default=current_options.get(
                    CONF_AI_TASK_TEMPERATURE, DEFAULT_AI_TASK_TEMPERATURE
                ),
            ): _slider(0.0, 2.0, 0.05),
            vol.Optional(
                CONF_AI_TASK_MAX_TOKENS,
                default=current_options.get(
                    CONF_AI_TASK_MAX_TOKENS, DEFAULT_AI_TASK_MAX_TOKENS
                ),
            ): _box_number(1, 16384, 1),
            vol.Optional(
                CONF_SCAN_INTERVAL,
                default=current_options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
            ): _box_number(15, 3600, 5, unit="s"),
            vol.Optional(
                CONF_DUAL_AI_ENABLED,
                default=current_options.get(
                    CONF_DUAL_AI_ENABLED, DEFAULT_DUAL_AI_ENABLED
                ),
            ): selector.BooleanSelector(),
            vol.Optional(CONF_SYS1_MODEL, default=default_sys1): _model_dropdown(
                models
            ),
            vol.Optional(CONF_SYS2_MODEL, default=default_sys2): _model_dropdown(
                models
            ),
            vol.Optional(
                CONF_SYS1_PROMPT,
                default=current_options.get(CONF_SYS1_PROMPT, DEFAULT_SYS1_PROMPT),
            ): selector.TemplateSelector(),
            vol.Optional(
                CONF_SYS2_PROMPT,
                default=current_options.get(CONF_SYS2_PROMPT, DEFAULT_SYS2_PROMPT),
            ): selector.TemplateSelector(),
            vol.Optional(
                CONF_SYS1_TEMPERATURE,
                default=current_options.get(
                    CONF_SYS1_TEMPERATURE, DEFAULT_SYS1_TEMPERATURE
                ),
            ): _slider(0.0, 1.0, 0.05),
            vol.Optional(
                CONF_SYS1_MAX_TOKENS,
                default=current_options.get(
                    CONF_SYS1_MAX_TOKENS, DEFAULT_SYS1_MAX_TOKENS
                ),
            ): _box_number(16, 1024, 8),
            vol.Optional(
                CONF_SYS1_TIMEOUT,
                default=current_options.get(CONF_SYS1_TIMEOUT, DEFAULT_SYS1_TIMEOUT),
            ): _box_number(2.0, 60.0, 1.0, unit="s"),
            vol.Optional(
                CONF_DUAL_AI_EXPOSED_ONLY,
                default=current_options.get(
                    CONF_DUAL_AI_EXPOSED_ONLY, DEFAULT_DUAL_AI_EXPOSED_ONLY
                ),
            ): selector.BooleanSelector(),
            vol.Optional(
                CONF_DUAL_AI_GRANULARITY,
                default=current_options.get(
                    CONF_DUAL_AI_GRANULARITY, DEFAULT_DUAL_AI_GRANULARITY
                ),
            ): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=[
                        selector.SelectOptionDict(
                            value="full",
                            label="Full (On / Off / Toggle)",
                        ),
                        selector.SelectOptionDict(
                            value="compact",
                            label="Compact (On / Off)",
                        ),
                        selector.SelectOptionDict(
                            value="state_aware",
                            label="Minimal (State-aware single action)",
                        ),
                    ],
                    mode=selector.SelectSelectorMode.DROPDOWN,
                )
            ),
            vol.Optional(
                CONF_DUAL_AI_MAX_CHOICES,
                default=current_options.get(
                    CONF_DUAL_AI_MAX_CHOICES, DEFAULT_DUAL_AI_MAX_CHOICES
                ),
            ): _box_number(10, 255, 1),
            vol.Optional(
                CONF_DECISIONS_API_ENABLED,
                default=current_options.get(
                    CONF_DECISIONS_API_ENABLED, DEFAULT_DECISIONS_API_ENABLED
                ),
            ): selector.BooleanSelector(),
            vol.Optional(
                CONF_DECISIONS_API_URL,
                default=current_options.get(
                    CONF_DECISIONS_API_URL, DEFAULT_DECISIONS_API_URL
                ),
            ): selector.TextSelector(),
            vol.Optional(
                CONF_DECISIONS_API_KEY,
                default=current_options.get(
                    CONF_DECISIONS_API_KEY, DEFAULT_DECISIONS_API_KEY
                ),
            ): selector.TextSelector(
                selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD)
            ),
            vol.Optional(
                CONF_LLM_HASS_API,
                default=current_options.get(CONF_LLM_HASS_API, []),
            ): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=hass_api_options,
                    multiple=True,
                    mode=selector.SelectSelectorMode.DROPDOWN,
                )
            ),
            vol.Optional(
                CONF_BRIEFING_ENABLED,
                default=current_options.get(
                    CONF_BRIEFING_ENABLED, DEFAULT_BRIEFING_ENABLED
                ),
            ): selector.BooleanSelector(),
            vol.Optional(
                CONF_BRIEFING_MODE,
                default=current_options.get(CONF_BRIEFING_MODE, DEFAULT_BRIEFING_MODE),
            ): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=[
                        selector.SelectOptionDict(
                            value="manual",
                            label="Manual / Automation only",
                        ),
                        selector.SelectOptionDict(
                            value="ui_open_cooldown",
                            label="On UI open (respecting cooldown)",
                        ),
                        selector.SelectOptionDict(
                            value="smart_habit",
                            label="Smart habit windows (learned usage)",
                        ),
                        selector.SelectOptionDict(
                            value="both",
                            label="UI open + smart habit learning",
                        ),
                    ],
                    mode=selector.SelectSelectorMode.DROPDOWN,
                )
            ),
            vol.Optional(
                CONF_BRIEFING_COOLDOWN_MINUTES,
                default=current_options.get(
                    CONF_BRIEFING_COOLDOWN_MINUTES,
                    DEFAULT_BRIEFING_COOLDOWN_MINUTES,
                ),
            ): _box_number(1, 1440, 1, unit="min"),
            vol.Optional(
                CONF_BRIEFING_MODEL,
                default=current_options.get(
                    CONF_BRIEFING_MODEL, DEFAULT_BRIEFING_MODEL
                ),
            ): _model_dropdown(models or [DEFAULT_BRIEFING_MODEL]),
            vol.Optional(
                CONF_BRIEFING_LANGUAGE,
                default=current_options.get(
                    CONF_BRIEFING_LANGUAGE, DEFAULT_BRIEFING_LANGUAGE
                ),
            ): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=[
                        selector.SelectOptionDict(
                            value="auto", label="Auto (HA language)"
                        ),
                        selector.SelectOptionDict(value="de", label="Deutsch (de)"),
                        selector.SelectOptionDict(value="en", label="English (en)"),
                    ],
                    custom_value=True,
                    mode=selector.SelectSelectorMode.DROPDOWN,
                )
            ),
            vol.Optional(
                CONF_BRIEFING_MAX_ENTITIES,
                default=current_options.get(
                    CONF_BRIEFING_MAX_ENTITIES, DEFAULT_BRIEFING_MAX_ENTITIES
                ),
            ): _box_number(10, 120, 5),
            vol.Optional(
                CONF_BRIEFING_INCLUDE_DOMAINS,
                default=current_options.get(
                    CONF_BRIEFING_INCLUDE_DOMAINS, DEFAULT_BRIEFING_INCLUDE_DOMAINS
                ),
            ): selector.SelectSelector(
                selector.SelectSelectorConfig(
                    options=BRIEFING_DOMAINS,
                    multiple=True,
                    mode=selector.SelectSelectorMode.DROPDOWN,
                )
            ),
            vol.Optional(
                CONF_BRIEFING_CUSTOM_FOCUS,
                default=current_options.get(
                    CONF_BRIEFING_CUSTOM_FOCUS, DEFAULT_BRIEFING_CUSTOM_FOCUS
                ),
            ): selector.TextSelector(selector.TextSelectorConfig(multiline=True)),
            vol.Optional(
                CONF_BRIEFING_HABIT_LEARNING,
                default=current_options.get(
                    CONF_BRIEFING_HABIT_LEARNING, DEFAULT_BRIEFING_HABIT_LEARNING
                ),
            ): selector.BooleanSelector(),
            vol.Optional(
                CONF_POSTGRES_URL,
                default=current_options.get(CONF_POSTGRES_URL, ""),
            ): selector.TextSelector(
                selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD)
            ),
        }
    )

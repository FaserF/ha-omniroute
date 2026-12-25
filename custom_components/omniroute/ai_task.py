"""Support for OmniRoute AI Task platform."""

from __future__ import annotations

import base64
import json
import re
import time
from datetime import UTC, datetime
from typing import Any

import aiohttp
from homeassistant.components.ai_task import (
    AITaskEntity,
    AITaskEntityFeature,
    GenDataTask,
    GenDataTaskResult,
    GenImageTask,
    GenImageTaskResult,
)
from homeassistant.components.conversation import ChatLog
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .client import OmniRouteClient
from .const import (
    CONF_AI_TASK_MAX_TOKENS,
    CONF_AI_TASK_MODEL,
    CONF_AI_TASK_PROMPT,
    CONF_AI_TASK_TEMPERATURE,
    DATA_CLIENT,
    DATA_COORDINATOR,
    DEFAULT_AI_TASK_MAX_TOKENS,
    DEFAULT_AI_TASK_MODEL,
    DEFAULT_AI_TASK_PROMPT,
    DEFAULT_AI_TASK_TEMPERATURE,
    DOMAIN,
    LOGGER,
)
from .coordinator import OmniRouteDataUpdateCoordinator
from .helpers import get_device_info


async def async_setup_entry(
    hass: HomeAssistant,
    entry: ConfigEntry,
    async_add_entities: AddEntitiesCallback,
) -> None:
    """Set up AI Task entities from config entry."""
    data = hass.data[DOMAIN][entry.entry_id]
    client: OmniRouteClient = data[DATA_CLIENT]
    coordinator: OmniRouteDataUpdateCoordinator = data[DATA_COORDINATOR]

    async_add_entities([OmniRouteAITaskEntity(entry, client, coordinator)])


class OmniRouteAITaskEntity(
    CoordinatorEntity[OmniRouteDataUpdateCoordinator], AITaskEntity
):
    """OmniRoute AI Task entity for smart home reasoning and generative workflows."""

    _attr_has_entity_name = True
    _attr_name = "Task Engine"
    _attr_translation_key = "task_engine"
    _attr_supported_features = (
        AITaskEntityFeature.GENERATE_DATA
        | AITaskEntityFeature.GENERATE_IMAGE
        | AITaskEntityFeature.SUPPORT_ATTACHMENTS
    )

    def __init__(
        self,
        entry: ConfigEntry,
        client: OmniRouteClient,
        coordinator: OmniRouteDataUpdateCoordinator,
    ) -> None:
        """Initialize the AI Task entity."""
        super().__init__(coordinator)
        self.entry = entry
        self.client = client
        self._attr_unique_id = f"{entry.entry_id}_ai_task"
        sw_version = coordinator.data.get("version") if coordinator.data else None
        self._attr_device_info = get_device_info(entry, sw_version)
        self._tasks_executed = 0
        self._last_latency_ms: float | None = None
        self._last_model_used: str | None = None
        self._last_task_timestamp: str | None = None
        self._status = "ready"

    @property
    def available(self) -> bool:
        """Keep AI task entity available even if periodic metadata polling fails."""
        return True

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return extra state attributes."""
        options = self.entry.options
        attrs: dict[str, Any] = {
            "status": self._status,
            "model": options.get(CONF_AI_TASK_MODEL, DEFAULT_AI_TASK_MODEL),
            "temperature": options.get(
                CONF_AI_TASK_TEMPERATURE, DEFAULT_AI_TASK_TEMPERATURE
            ),
            "max_tokens": options.get(
                CONF_AI_TASK_MAX_TOKENS, DEFAULT_AI_TASK_MAX_TOKENS
            ),
            "tasks_executed": self._tasks_executed,
        }
        if self._last_latency_ms is not None:
            attrs["last_latency_ms"] = self._last_latency_ms
        if self._last_model_used is not None:
            attrs["last_model_used"] = self._last_model_used
        if self._last_task_timestamp is not None:
            attrs["last_task_timestamp"] = self._last_task_timestamp
        return attrs

    async def async_execute_task(
        self,
        prompt: str,
        system_prompt: str | None = None,
        model: str | None = None,
        temperature: float | None = None,
        max_tokens: int | None = None,
        response_format: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        """Execute a generative AI task."""
        options = self.entry.options
        chosen_model = model or options.get(CONF_AI_TASK_MODEL, DEFAULT_AI_TASK_MODEL)
        chosen_prompt = system_prompt or options.get(
            CONF_AI_TASK_PROMPT, DEFAULT_AI_TASK_PROMPT
        )
        chosen_temp = (
            temperature
            if temperature is not None
            else options.get(CONF_AI_TASK_TEMPERATURE, DEFAULT_AI_TASK_TEMPERATURE)
        )
        chosen_max_tokens = (
            max_tokens
            if max_tokens is not None
            else options.get(CONF_AI_TASK_MAX_TOKENS, DEFAULT_AI_TASK_MAX_TOKENS)
        )

        messages = [
            {"role": "system", "content": chosen_prompt},
            {"role": "user", "content": prompt},
        ]

        self._status = "executing"
        self.async_write_ha_state()

        start = time.perf_counter()
        try:
            resp = await self.client.async_chat_completion(
                messages=messages,
                model=chosen_model,
                temperature=chosen_temp,
                max_tokens=chosen_max_tokens,
            )
            self._last_latency_ms = round((time.perf_counter() - start) * 1000, 2)
            self._tasks_executed += 1
            self._last_model_used = chosen_model
            self._last_task_timestamp = datetime.now(UTC).isoformat()
            self._status = "ready"
            self.async_write_ha_state()

            choices = resp.get("choices", [])
            content = ""
            if choices and "message" in choices[0]:
                content = choices[0]["message"].get("content", "")

            return {
                "success": True,
                "model": chosen_model,
                "latency_ms": self._last_latency_ms,
                "response": content,
                "usage": resp.get("usage", {}),
            }
        except Exception as err:
            self._status = "error"
            self.async_write_ha_state()
            LOGGER.error("AI Task execution failed: %s", err)
            raise

    async def async_generate_image(
        self,
        prompt: str,
        model: str = "flux-schnell",
        size: str = "1024x1024",
        quality: str = "standard",
        n: int = 1,
    ) -> list[str]:
        """Generate images matching prompt."""
        return await self.client.async_generate_image(
            prompt=prompt,
            model=model,
            size=size,
            quality=quality,
            n=n,
        )

    async def async_analyze_image(
        self,
        prompt: str,
        image_url: str,
        model: str | None = None,
    ) -> str:
        """Analyze an image using vision model."""
        options = self.entry.options
        chosen_model = model or options.get(CONF_AI_TASK_MODEL, DEFAULT_AI_TASK_MODEL)

        messages = [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": prompt},
                    {"type": "image_url", "image_url": {"url": image_url}},
                ],
            }
        ]

        resp = await self.client.async_chat_completion(
            messages=messages,
            model=chosen_model,
        )
        choices = resp.get("choices", [])
        if choices and "message" in choices[0]:
            return str(choices[0]["message"].get("content", ""))
        return ""

    async def _async_generate_data(
        self, task: GenDataTask, chat_log: ChatLog
    ) -> GenDataTaskResult:
        """Handle Home Assistant data generation task (e.g. suggest automation names)."""
        options = self.entry.options
        system_prompt = options.get(CONF_AI_TASK_PROMPT, DEFAULT_AI_TASK_PROMPT)
        instructions = getattr(task, "instructions", "") or (
            "You are an intelligent home assistant. Provide clear, concise answers."
        )
        messages: list[dict[str, Any]] = [{"role": "system", "content": system_prompt}]

        if hasattr(chat_log, "content") and chat_log.content:
            for item in chat_log.content:
                r = getattr(item, "role", "user")
                c = getattr(item, "content", "")
                if r in ("user", "assistant", "system") and c:
                    messages.append({"role": r, "content": str(c)})
        elif hasattr(chat_log, "messages") and chat_log.messages:
            for m in chat_log.messages:
                if isinstance(m, dict):
                    messages.append(m)

        if len(messages) == 1:
            messages.append({"role": "user", "content": instructions})

        chosen_model = options.get(CONF_AI_TASK_MODEL, DEFAULT_AI_TASK_MODEL)
        chosen_temp = options.get(CONF_AI_TASK_TEMPERATURE, DEFAULT_AI_TASK_TEMPERATURE)
        chosen_max_tokens = options.get(
            CONF_AI_TASK_MAX_TOKENS, DEFAULT_AI_TASK_MAX_TOKENS
        )

        start = time.perf_counter()
        resp = await self.client.async_chat_completion(
            messages=messages,
            model=chosen_model,
            temperature=chosen_temp,
            max_tokens=chosen_max_tokens,
        )
        self._last_latency_ms = round((time.perf_counter() - start) * 1000, 2)
        self._tasks_executed += 1
        self._last_model_used = chosen_model
        self._last_task_timestamp = datetime.now(UTC).isoformat()

        choices = resp.get("choices", [])
        content = ""
        if choices and "message" in choices[0]:
            content = str(choices[0]["message"].get("content", ""))

        data_result: Any = content
        if getattr(task, "structure", None):
            cleaned = re.sub(
                r"^```(?:json)?\s*|\s*```$", "", content.strip(), flags=re.IGNORECASE
            ).strip()
            try:
                data_result = json.loads(cleaned)
            except (json.JSONDecodeError, TypeError) as parse_err:
                LOGGER.debug("Could not parse structured task JSON: %s", parse_err)
                data_result = content

        cid = (
            getattr(chat_log, "conversation_id", None) or f"{self.entry.entry_id}_task"
        )
        return GenDataTaskResult(conversation_id=cid, data=data_result)

    async def _async_generate_image(
        self, task: GenImageTask, chat_log: ChatLog
    ) -> GenImageTaskResult:
        """Handle Home Assistant image generation task."""
        prompt = getattr(task, "instructions", "") or getattr(task, "prompt", "")
        model = "flux-schnell"
        images = await self.async_generate_image(prompt=prompt, model=model)
        first = images[0] if images else ""
        image_bytes = b""
        mime_type = "image/png"

        if first.startswith("data:") and ";base64," in first:
            header, b64_payload = first.split(";base64,", 1)
            mime_type = header[5:] or "image/png"
            image_bytes = base64.b64decode(b64_payload)
        elif first.startswith(("http://", "https://")):
            async with self.client._session.get(
                first, timeout=aiohttp.ClientTimeout(total=60)
            ) as resp:
                if resp.status == 200:
                    image_bytes = await resp.read()
                    ct = resp.headers.get("Content-Type")
                    if ct:
                        mime_type = ct.split(";", 1)[0].strip()
        elif first:
            image_bytes = base64.b64decode(first)

        if not image_bytes:
            raise HomeAssistantError(
                "OmniRoute image generation returned no image data"
            )

        cid = (
            getattr(chat_log, "conversation_id", None) or f"{self.entry.entry_id}_image"
        )
        return GenImageTaskResult(
            image_data=image_bytes,
            conversation_id=cid,
            mime_type=mime_type,
            model=model,
            revised_prompt=prompt,
        )

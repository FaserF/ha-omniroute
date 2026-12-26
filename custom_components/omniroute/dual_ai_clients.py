"""Prompt rendering, LLM client calls, and weather helpers for Dual-AI mode."""

from __future__ import annotations

import asyncio
import json
import uuid
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers import llm, template
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .client import OmniRouteClient
from .const import LOGGER, MAX_TOOL_ITERATIONS
from .dual_ai_helpers import (
    execute_llm_tool,
    format_llm_tools,
    get_triage_cache,
    strip_thinking,
)


def render_dual_prompt(
    hass: HomeAssistant,
    tpl: str,
    room_ctx: str,
    device_ctx: str,
    now_str: str,
) -> str:
    """Safely substitute context placeholders and render optional Jinja templates."""
    rendered = (
        tpl.replace("{room}", room_ctx)
        .replace("{device}", device_ctx)
        .replace("{time}", now_str)
    )
    try:
        return template.Template(rendered, hass).async_render(parse_result=False)
    except Exception as exc:  # noqa: BLE001
        LOGGER.debug("Prompt template render skipped/failed: %s", exc)
        return rendered


async def call_decisions_api(
    hass: HomeAssistant,
    url: str,
    api_key: str,
    model: str,
    sys_prompt: str,
    user_text: str,
    choices: list[str],
    timeout_s: float,
) -> str:
    """Call OpenRouter-compatible /api/alpha/decisions endpoint."""
    session = async_get_clientsession(hass)
    headers = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"
    payload = {
        "model": model,
        "state": {"context": sys_prompt, "user_command": user_text},
        "questions": [
            {
                "id": "intent",
                "prompt": "Select the single best action or CHAT.",
                "choices": choices,
            }
        ],
    }
    async with asyncio.timeout(timeout_s):
        async with session.post(url, headers=headers, json=payload) as resp:
            resp.raise_for_status()
            data = await resp.json()
    decisions = data.get("decisions") or []
    if decisions and isinstance(decisions[0], dict):
        return str(decisions[0].get("choice") or "CHAT").strip()
    return str(data.get("choice") or "CHAT").strip()


async def call_sys1_chat(
    client: OmniRouteClient,
    model: str,
    sys_prompt: str,
    user_text: str,
    choices: list[str],
    temperature: float,
    max_tokens: int,
    timeout_s: float,
) -> str:
    """Route via OmniRoute /v1/chat/completions and match output to choices."""
    choice_list = "\n".join(f"- {c}" for c in choices)
    cache_key = ""
    if temperature == 0.0:
        cache_key = json.dumps(
            [model, sys_prompt, user_text, choices], ensure_ascii=False
        )
        cached = get_triage_cache().get(cache_key)
        if isinstance(cached, str) and cached:
            return cached
    messages = [
        {
            "role": "system",
            "content": (
                f"{sys_prompt}\n\n"
                "Respond with ONLY the exact choice string from the list below "
                "(no punctuation, no explanation).\n"
                f"CHOICES:\n{choice_list}"
            ),
        },
        {"role": "user", "content": user_text},
    ]
    async with asyncio.timeout(timeout_s):
        resp = await client.async_chat_completion(
            messages=messages,
            model=model,
            temperature=temperature,
            top_p=1.0,
            max_tokens=max_tokens,
        )
    raw = strip_thinking(
        str(
            ((resp.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
        )
    ).strip()
    decision = "CHAT"
    if raw in choices:
        decision = raw
    else:
        raw_lower = raw.lower()
        for c in choices:
            if c.lower() == raw_lower or c.lower() in raw_lower:
                decision = c
                break
    if cache_key:
        get_triage_cache().set(cache_key, decision)
    return decision


async def call_sys2(
    client: OmniRouteClient,
    model: str,
    sys_prompt: str,
    sys_user: str,
    temperature: float,
    top_p: float,
    max_tokens: int,
    llm_api: llm.APIInstance | None = None,
    format_tools_fn: Any = None,
    execute_tool_fn: Any = None,
) -> str:
    """Execute System 2 response generation with optional reactive HA LLM/MCP tools."""
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": sys_prompt},
        {"role": "user", "content": sys_user},
    ]
    fmt_fn = format_tools_fn or format_llm_tools
    exec_fn = execute_tool_fn or execute_llm_tool
    tools = (
        fmt_fn(llm_api)
        if llm_api and getattr(llm_api, "tools", None)
        else None
    )
    if llm_api and getattr(llm_api, "api_prompt", None):
        messages[0]["content"] = f"{sys_prompt}\n\n{llm_api.api_prompt}"

    for _ in range(MAX_TOOL_ITERATIONS):
        resp = await client.async_chat_completion(
            messages=messages,
            model=model,
            temperature=temperature,
            top_p=top_p,
            max_tokens=max_tokens,
            tools=tools,
        )
        msg = (resp.get("choices") or [{}])[0].get("message") or {}
        tool_calls = msg.get("tool_calls")
        if not tool_calls or llm_api is None:
            return strip_thinking(str(msg.get("content") or ""))
        messages.append(msg)
        for call in tool_calls:
            fn = call.get("function") or {}
            fn_name = str(fn.get("name") or "")
            tool_out = await exec_fn(llm_api, fn_name, fn.get("arguments"))
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": str(call.get("id") or uuid.uuid4().hex),
                    "name": fn_name,
                    "content": json.dumps(tool_out),
                }
            )
    return "I completed the tool calls, but reached the maximum reasoning steps."


async def execute_weather_action(
    hass: HomeAssistant, entity_id: str
) -> dict[str, Any]:
    """Fetch current state plus daily and hourly forecasts for a weather entity."""
    try:
        weather_state = hass.states.get(entity_id)
        daily_forecasts = None
        hourly_forecasts = None
        for f_type in ("daily", "hourly"):
            try:
                res = await hass.services.async_call(
                    "weather",
                    "get_forecasts",
                    {"entity_id": entity_id, "type": f_type},
                    blocking=True,
                    return_response=True,
                )
                if f_type == "daily":
                    daily_forecasts = res
                else:
                    hourly_forecasts = res
            except Exception as f_err:  # noqa: BLE001
                LOGGER.debug(
                    "Weather %s forecast failed for %s: %s",
                    f_type,
                    entity_id,
                    f_err,
                )
        return {
            "status": "success",
            "current": weather_state.state if weather_state else "unknown",
            "attributes": dict(weather_state.attributes) if weather_state else {},
            "daily_forecasts": daily_forecasts,
            "hourly_forecasts": hourly_forecasts,
        }
    except Exception as err:  # noqa: BLE001
        LOGGER.warning("Weather fetch failed for %s: %s", entity_id, err)
        return {"status": "error", "message": str(err)}

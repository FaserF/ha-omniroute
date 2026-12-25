"""System 1 & 2 Dual-AI conversation engine for OmniRoute."""

from __future__ import annotations

import asyncio
import datetime
import json
import re
import uuid
from typing import Any

import aiohttp
from homeassistant.components.conversation import ConversationInput, ConversationResult
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers import (
    area_registry as ar,
)
from homeassistant.helpers import (
    device_registry as dr,
)
from homeassistant.helpers import (
    entity_registry as er,
)
from homeassistant.helpers import (
    intent,
    llm,
    template,
)
from homeassistant.helpers import (
    service as service_helper,
)
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .client import OmniRouteClient
from .const import (
    CONF_CHAT_MODEL,
    CONF_DECISIONS_API_ENABLED,
    CONF_DECISIONS_API_KEY,
    CONF_DECISIONS_API_URL,
    CONF_DUAL_AI_EXPOSED_ONLY,
    CONF_DUAL_AI_GRANULARITY,
    CONF_DUAL_AI_MAX_CHOICES,
    CONF_LLM_HASS_API,
    CONF_MAX_TOKENS,
    CONF_SYS1_MAX_TOKENS,
    CONF_SYS1_MODEL,
    CONF_SYS1_PROMPT,
    CONF_SYS1_TEMPERATURE,
    CONF_SYS1_TIMEOUT,
    CONF_SYS2_MODEL,
    CONF_SYS2_PROMPT,
    CONF_TEMPERATURE,
    CONF_TOP_P,
    DEFAULT_DECISIONS_API_ENABLED,
    DEFAULT_DUAL_AI_EXPOSED_ONLY,
    DEFAULT_DUAL_AI_GRANULARITY,
    DEFAULT_DUAL_AI_MAX_CHOICES,
    DEFAULT_MAX_TOKENS,
    DEFAULT_SYS1_MAX_TOKENS,
    DEFAULT_SYS1_MODEL,
    DEFAULT_SYS1_PROMPT,
    DEFAULT_SYS1_TEMPERATURE,
    DEFAULT_SYS1_TIMEOUT,
    DEFAULT_SYS2_MODEL,
    DEFAULT_SYS2_PROMPT,
    DEFAULT_TEMPERATURE,
    DEFAULT_TOP_P,
    DOMAIN,
    LOGGER,
    MAX_TOOL_ITERATIONS,
)
from .dual_ai_helpers import (
    build_choices,
    execute_llm_tool,
    extract_light_attributes,
    format_llm_tools,
    get_triage_cache,
    is_decision_model,
    is_entity_exposed,
    normalize_text,
    resolve_context,
    strip_thinking,
)
from .omniroute_spec_helpers import parse_llm_json

# Re-exported for compatibility with tests and sibling modules
__all__ = [
    "_build_choices",
    "_format_llm_tools",
    "_is_entity_exposed",
    "async_process_dual_ai",
    "extract_light_attributes",
    "is_decision_model",
    "normalize_text",
    "resolve_context",
    "strip_thinking",
]

_format_llm_tools = format_llm_tools
_execute_llm_tool = execute_llm_tool
_is_entity_exposed = is_entity_exposed


async def _build_choices(
    hass: HomeAssistant,
    user_text: str,
    room_context: str,
    exposed_only: bool,
    granularity: str,
    max_choices: int,
) -> tuple[list[str], dict[str, dict[str, Any]]]:
    """Build prioritized action choices and metadata map capped at max_choices."""
    return await build_choices(
        hass,
        user_text,
        room_context,
        exposed_only,
        granularity,
        max_choices,
        exposed_fn=_is_entity_exposed,
        er_mod=er,
        ar_mod=ar,
        dr_mod=dr,
        service_mod=service_helper,
    )


def _render_dual_prompt(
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


async def _call_decisions_api(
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


async def _call_sys1_chat(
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
        cache_key = json.dumps([model, sys_prompt, user_text, choices], ensure_ascii=False)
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


async def _call_sys2(
    client: OmniRouteClient,
    model: str,
    sys_prompt: str,
    sys_user: str,
    temperature: float,
    top_p: float,
    max_tokens: int,
    llm_api: llm.APIInstance | None = None,
) -> str:
    """Execute System 2 response generation with optional reactive HA LLM/MCP tools."""
    messages: list[dict[str, Any]] = [
        {"role": "system", "content": sys_prompt},
        {"role": "user", "content": sys_user},
    ]
    tools = (
        _format_llm_tools(llm_api)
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
            tool_out = await _execute_llm_tool(llm_api, fn_name, fn.get("arguments"))
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": str(call.get("id") or uuid.uuid4().hex),
                    "name": fn_name,
                    "content": json.dumps(tool_out),
                }
            )
    return "I completed the tool calls, but reached the maximum reasoning steps."


async def _execute_weather_action(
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


async def _execute_routed_action(
    hass: HomeAssistant,
    client: OmniRouteClient,
    sys2_model: str,
    user_text: str,
    room_ctx: str,
    device_ctx: str,
    action_data: dict[str, Any],
) -> dict[str, Any]:
    """Execute the routed HA domain/service call and return its Action State dict."""
    domain = str(action_data.get("domain", "chat"))
    service = str(action_data.get("service", ""))
    entity_id = action_data.get("entity_id")

    if domain == "weather" and entity_id:
        return await _execute_weather_action(hass, entity_id)

    if domain == "script" and action_data.get("script_template") and entity_id:
        script_tpl = action_data["script_template"]
        param_prompt = (
            f'Room: "{room_ctx}"\nDevice: "{device_ctx}"\n'
            f'User Command: "{user_text}"\n'
            f"Fill this JSON object with appropriate parameter values (return ONLY valid JSON): "
            f"{json.dumps(script_tpl)}"
        )
        try:
            raw_params = await _call_sys2(
                client,
                sys2_model,
                "Return ONLY valid JSON.",
                param_prompt,
                0.0,
                1.0,
                256,
            )
            parsed_vars = parse_llm_json(raw_params, default={})
            svc_vars = parsed_vars if isinstance(parsed_vars, dict) else {}
            svc_name = entity_id.split(".", 1)[1]
            await hass.services.async_call("script", svc_name, svc_vars, blocking=True)
            return {
                "status": "success",
                "action": f"script.{svc_name}",
                "variables": svc_vars,
            }
        except Exception as err:  # noqa: BLE001
            LOGGER.warning("Parameterized script %s failed: %s", entity_id, err)
            return {"status": "error", "message": str(err)}

    if domain != "chat" and domain and service and entity_id:
        target_state = hass.states.get(entity_id)
        if target_state is None or target_state.state in ("unavailable", "unknown"):
            LOGGER.warning("Skipping service call; %s is unavailable", entity_id)
            return {
                "status": "error",
                "message": f"Target entity {entity_id} is unavailable.",
            }
        service_data: dict[str, Any] = {"entity_id": entity_id}
        if domain == "light":
            light_attrs = extract_light_attributes(user_text, target_state)
            if light_attrs:
                if service == "turn_off" and not re.search(
                    r"\boff\b", user_text.lower()
                ):
                    service = "turn_on"
                if service == "turn_on":
                    service_data.update(light_attrs)
        try:
            await hass.services.async_call(domain, service, service_data, blocking=True)
            return {"status": "success", "action": f"{service} {entity_id}"}
        except Exception as err:  # noqa: BLE001
            LOGGER.warning(
                "Service call %s.%s failed for %s: %s",
                domain,
                service,
                entity_id,
                err,
            )
            return {"status": "error", "message": str(err)}

    return {"status": "skipped", "message": "User asked a general question."}


async def async_process_dual_ai(
    hass: HomeAssistant,
    entry: ConfigEntry,
    client: OmniRouteClient,
    user_input: ConversationInput,
    agent_id: str | None = None,
) -> ConversationResult:
    """Run the System 1 (Router) + System 2 (Responder) Dual-AI pipeline."""
    options = entry.options
    sys1_model = options.get(CONF_SYS1_MODEL, DEFAULT_SYS1_MODEL)
    sys2_model = options.get(CONF_SYS2_MODEL) or options.get(
        CONF_CHAT_MODEL, DEFAULT_SYS2_MODEL
    )
    sys1_tpl = options.get(CONF_SYS1_PROMPT, DEFAULT_SYS1_PROMPT)
    sys2_tpl = options.get(CONF_SYS2_PROMPT, DEFAULT_SYS2_PROMPT)
    exposed_only = bool(
        options.get(CONF_DUAL_AI_EXPOSED_ONLY, DEFAULT_DUAL_AI_EXPOSED_ONLY)
    )
    granularity = str(
        options.get(CONF_DUAL_AI_GRANULARITY, DEFAULT_DUAL_AI_GRANULARITY)
    )
    max_choices = int(
        options.get(CONF_DUAL_AI_MAX_CHOICES, DEFAULT_DUAL_AI_MAX_CHOICES)
    )
    sys1_temp = float(options.get(CONF_SYS1_TEMPERATURE, DEFAULT_SYS1_TEMPERATURE))
    sys1_max_tokens = int(options.get(CONF_SYS1_MAX_TOKENS, DEFAULT_SYS1_MAX_TOKENS))
    sys1_timeout = float(options.get(CONF_SYS1_TIMEOUT, DEFAULT_SYS1_TIMEOUT))
    decisions_enabled = bool(
        options.get(CONF_DECISIONS_API_ENABLED, DEFAULT_DECISIONS_API_ENABLED)
    )
    decisions_url = str(options.get(CONF_DECISIONS_API_URL, "")).strip()
    decisions_key = str(options.get(CONF_DECISIONS_API_KEY, "")).strip()

    room_ctx, device_ctx = resolve_context(hass, user_input.device_id)
    now_str = datetime.datetime.now().strftime("%Y-%m-%d %H:%M")

    sys1_prompt = _render_dual_prompt(hass, sys1_tpl, room_ctx, device_ctx, now_str)
    sys2_prompt = _render_dual_prompt(hass, sys2_tpl, room_ctx, device_ctx, now_str)

    choices, action_map = await _build_choices(
        hass, user_input.text, room_ctx, exposed_only, granularity, max_choices
    )

    intent_response = intent.IntentResponse(language=user_input.language)

    try:
        if decisions_enabled and decisions_url and is_decision_model(sys1_model):
            decision = await _call_decisions_api(
                hass,
                decisions_url,
                decisions_key,
                sys1_model,
                sys1_prompt,
                user_input.text,
                choices,
                sys1_timeout,
            )
        else:
            decision = await _call_sys1_chat(
                client,
                sys1_model,
                sys1_prompt,
                user_input.text,
                choices,
                sys1_temp,
                sys1_max_tokens,
                sys1_timeout,
            )
    except (TimeoutError, aiohttp.ClientError, Exception) as err:  # noqa: BLE001
        LOGGER.warning("System 1 router failed (%s); falling back to CHAT", err)
        decision = "CHAT"

    action_data = action_map.get(decision, {"domain": "chat"})
    domain = str(action_data.get("domain", "chat"))
    action_state = await _execute_routed_action(
        hass,
        client,
        sys2_model,
        user_input.text,
        room_ctx,
        device_ctx,
        action_data,
    )

    llm_api: llm.APIInstance | None = None
    if domain == "chat":
        llm_api_ids = options.get(CONF_LLM_HASS_API) or []
        if isinstance(llm_api_ids, str):
            llm_api_ids = [llm_api_ids]
        if llm_api_ids:
            llm_context = llm.LLMContext(
                platform=DOMAIN,
                context=getattr(user_input, "context", None),
                language=user_input.language,
                assistant="conversation",
                device_id=user_input.device_id,
                agent_id=agent_id,
            )
            try:
                llm_api = await llm.async_get_api(hass, llm_api_ids, llm_context)
            except HomeAssistantError as err:
                LOGGER.warning("Failed to load LLM APIs %s: %s", llm_api_ids, err)

    if domain == "chat":
        sys2_user = (
            f'Room: "{room_ctx}"\nDevice: "{device_ctx}"\nQuestion: "{user_input.text}"'
        )
    else:
        sys2_user = (
            f'Room: "{room_ctx}"\nDevice: "{device_ctx}"\n'
            f'User Command: "{user_input.text}"\n'
            f"Action State: {json.dumps(action_state)}\n"
            f"Decision Output: {decision}"
        )

    try:
        spoken_reply = await _call_sys2(
            client,
            sys2_model,
            sys2_prompt,
            sys2_user,
            float(options.get(CONF_TEMPERATURE, DEFAULT_TEMPERATURE)),
            float(options.get(CONF_TOP_P, DEFAULT_TOP_P)),
            int(options.get(CONF_MAX_TOKENS, DEFAULT_MAX_TOKENS)),
            llm_api=llm_api,
        )
    except Exception as err:  # noqa: BLE001
        LOGGER.error("System 2 Error: %s", err)
        spoken_reply = (
            "Action completed, but the reply generator failed."
            if domain != "chat"
            else f"Error communicating with OmniRoute: {err}"
        )

    intent_response.async_set_speech(spoken_reply)
    return ConversationResult(
        response=intent_response, conversation_id=user_input.conversation_id
    )

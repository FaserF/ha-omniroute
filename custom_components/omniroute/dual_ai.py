"""System 1 & 2 Dual-AI conversation engine for OmniRoute."""

from __future__ import annotations

import asyncio
import datetime
import json
import re
import uuid
from typing import Any

import aiohttp
from homeassistant.components import conversation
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

VALID_DOMAINS: frozenset[str] = frozenset(
    {
        "light",
        "switch",
        "climate",
        "fan",
        "cover",
        "media_player",
        "script",
        "scene",
        "weather",
    }
)

ACTION_SERVICE_MAP: dict[str, str] = {
    "TURN_ON": "turn_on",
    "TURN_OFF": "turn_off",
    "TOGGLE": "toggle",
    "OPEN": "open_cover",
    "CLOSE": "close_cover",
    "EXECUTE": "turn_on",
}

COLOR_TEMP_PRESETS_KELVIN: dict[str, int] = {
    "warm white": 2700,
    "soft white": 3000,
    "neutral white": 4000,
    "daylight": 4500,
    "cool white": 5500,
}

RGB_COLOR_PRESETS: dict[str, tuple[int, int, int]] = {
    "red": (255, 0, 0),
    "green": (0, 255, 0),
    "blue": (0, 0, 255),
    "yellow": (255, 255, 0),
    "orange": (255, 165, 0),
    "purple": (128, 0, 128),
    "pink": (255, 105, 180),
    "cyan": (0, 255, 255),
    "teal": (0, 128, 128),
    "magenta": (255, 0, 255),
    "white": (255, 255, 255),
}


def normalize_text(text: str) -> str:
    """Normalize curly quotes/apostrophes and whitespace for matching."""
    return (
        text.replace("\u2019", "'")
        .replace("\u2018", "'")
        .replace("\u201c", '"')
        .replace("\u201d", '"')
        .strip()
    )


def strip_thinking(text: str) -> str:
    """Remove <think>...</think> reasoning blocks from spoken replies."""
    return re.sub(r"<think>.*?</think>", "", text, flags=re.DOTALL).strip()


def is_decision_model(model_name: str) -> bool:
    """Return True if the model identifier targets a structured Decisions API model."""
    lower = (model_name or "").lower()
    return (
        lower.startswith("perplexity/pplx-decider")
        or lower.startswith("liquid/d1.1")
        or lower.startswith("typesafe/")
        or "decider" in lower
        or "decision" in lower
    )


def resolve_context(hass: HomeAssistant, device_id: str | None) -> tuple[str, str]:
    """Resolve originating (room, device) names from device_id."""
    room = "Unknown Area"
    device = "Unknown Device"
    if not device_id:
        return room, device
    try:
        dev_reg = dr.async_get(hass)
        area_reg = ar.async_get(hass)
        dev_entry = dev_reg.async_get(device_id)
        if dev_entry is None:
            return room, device
        device = dev_entry.name_by_user or dev_entry.name or device
        if dev_entry.area_id:
            area_entry = area_reg.async_get_area(dev_entry.area_id)
            if area_entry and area_entry.name:
                room = area_entry.name
    except Exception as err:  # noqa: BLE001
        LOGGER.debug("Context resolution failed for device_id=%s: %s", device_id, err)
    return room, device


def extract_light_attributes(user_text: str, target_state: Any) -> dict[str, Any]:
    """Extract brightness_pct, color_temp_kelvin, and rgb_color from user command."""
    lower = normalize_text(user_text).lower()
    attrs: dict[str, Any] = {}

    pct_match = re.search(r"\b(\d{1,3})\s*(?:%|percent\b|prozent\b)", lower)
    if pct_match:
        pct = max(0, min(100, int(pct_match.group(1))))
        attrs["brightness_pct"] = pct

    for preset_name, kelvin in COLOR_TEMP_PRESETS_KELVIN.items():
        if preset_name in lower:
            attrs["color_temp_kelvin"] = kelvin
            break

    if "color_temp_kelvin" not in attrs:
        for color_name, rgb in RGB_COLOR_PRESETS.items():
            if re.search(rf"\b{re.escape(color_name)}\b", lower):
                attrs["rgb_color"] = list(rgb)
                break

    if target_state is not None and not attrs:
        return {}
    return attrs


def _format_llm_tools(llm_api: llm.APIInstance) -> list[dict[str, Any]]:
    """Convert Home Assistant llm.Tool list into OpenAI function schemas."""
    try:
        import probatio
    except ImportError:
        probatio = None

    unsupported_keys = {"oneOf", "anyOf", "allOf"}
    formatted: list[dict[str, Any]] = []
    for tool in llm_api.tools:
        if probatio is not None:
            schema = probatio.to_openapi(
                tool.parameters,
                custom_serializer=llm_api.custom_serializer,
                openapi_version="3.1.0",
            )
        elif isinstance(tool.parameters, dict):
            schema = dict(tool.parameters)
        else:
            schema = {"type": "object", "properties": {}}
        schema = {k: v for k, v in schema.items() if k not in unsupported_keys}
        func_def: dict[str, Any] = {"name": tool.name, "parameters": schema}
        if tool.description:
            func_def["description"] = tool.description
        formatted.append({"type": "function", "function": func_def})
    return formatted


async def _execute_llm_tool(
    llm_api: llm.APIInstance, tool_name: str, raw_args: Any
) -> dict[str, Any]:
    """Execute a Home Assistant llm.Tool safely and return a JSON-serializable dict."""
    if isinstance(raw_args, dict):
        tool_args = raw_args
    elif isinstance(raw_args, str) and raw_args.strip():
        try:
            parsed = json.loads(raw_args)
        except json.JSONDecodeError as err:
            return {"error": f"Invalid JSON arguments for {tool_name}: {err}"}
        if not isinstance(parsed, dict):
            return {"error": f"Tool arguments for {tool_name} must be a JSON object."}
        tool_args = parsed
    else:
        tool_args = {}

    try:
        result = await llm_api.async_call_tool(
            llm.ToolInput(id=uuid.uuid4().hex, tool_name=tool_name, tool_args=tool_args)
        )
    except Exception as err:  # noqa: BLE001
        LOGGER.warning("LLM tool %s execution failed: %s", tool_name, err)
        return {"error": str(err)}
    return result if isinstance(result, dict) else {"result": result}


def _is_entity_exposed(hass: HomeAssistant, entity_id: str) -> bool:
    """Return True if entity is exposed to Home Assistant Assist."""
    try:
        from homeassistant.components.homeassistant.exposed_entities import (
            async_should_expose,
        )

        return bool(async_should_expose(hass, conversation.DOMAIN, entity_id))
    except Exception:  # noqa: BLE001
        return True


async def _build_choices(
    hass: HomeAssistant,
    user_text: str,
    room_context: str,
    exposed_only: bool,
    granularity: str,
    max_choices: int,
) -> tuple[list[str], dict[str, dict[str, Any]]]:
    """Build prioritized action choices and metadata map capped at max_choices."""
    query_words = {
        w
        for w in re.findall(r"[a-z0-9]+", normalize_text(user_text).lower())
        if len(w) >= 2
    }
    ent_reg = er.async_get(hass)
    area_reg = ar.async_get(hass)
    dev_reg = dr.async_get(hass)

    script_descriptions: dict[str, Any] = {}
    try:
        all_descs = await service_helper.async_get_all_descriptions(hass)
        script_descriptions = all_descs.get("script", {}) or {}
    except Exception as err:  # noqa: BLE001
        LOGGER.debug("Could not fetch script descriptions: %s", err)

    candidates: list[tuple[int, str, dict[str, Any]]] = []

    for state in hass.states.async_all():
        entity_id = state.entity_id
        domain = entity_id.split(".", 1)[0]
        if domain not in VALID_DOMAINS:
            continue
        if state.state in ("unavailable", "unknown"):
            continue

        is_exposed = _is_entity_exposed(hass, entity_id)
        if exposed_only and not is_exposed:
            continue

        friendly = normalize_text(state.attributes.get("friendly_name") or entity_id)
        area_name = ""
        try:
            ent_entry = ent_reg.async_get(entity_id)
            area_id = ent_entry.area_id if ent_entry else None
            if not area_id and ent_entry and ent_entry.device_id:
                dev_entry = dev_reg.async_get(ent_entry.device_id)
                area_id = dev_entry.area_id if dev_entry else None
            if area_id:
                area_obj = area_reg.async_get_area(area_id)
                if area_obj and area_obj.name:
                    area_name = area_obj.name
        except Exception as err:  # noqa: BLE001
            LOGGER.debug("Area lookup failed for %s: %s", entity_id, err)

        label_suffix = f" ({friendly} - {area_name})" if area_name else f" ({friendly})"

        score = 100 if is_exposed else 0
        searchable = f"{entity_id} {friendly} {area_name}".lower()
        for w in query_words:
            if w in searchable:
                score += 30
        if area_name and room_context.lower() == area_name.lower():
            score += 20

        actions: list[tuple[str, str, dict[str, Any]]] = []
        if domain == "weather":
            actions.append(("GET_WEATHER", "get_forecasts", {}))
        elif domain == "script":
            svc_name = entity_id.split(".", 1)[1]
            fields = (script_descriptions.get(svc_name) or {}).get("fields") or {}
            if fields:
                template_obj = dict.fromkeys(fields, "")
                actions.append(
                    (
                        f"EXECUTE {entity_id}{label_suffix} params={json.dumps(template_obj)}",
                        "turn_on",
                        {"script_template": template_obj},
                    )
                )
            else:
                actions.append(("EXECUTE", "turn_on", {}))
        elif domain == "scene":
            actions.append(("EXECUTE", "turn_on", {}))
        elif domain == "cover":
            if granularity == "state_aware":
                verb = "CLOSE" if state.state == "open" else "OPEN"
                actions.append((verb, ACTION_SERVICE_MAP[verb], {}))
            else:
                actions.append(("OPEN", "open_cover", {}))
                actions.append(("CLOSE", "close_cover", {}))
        else:
            if granularity == "state_aware":
                verb = "TURN_OFF" if state.state == "on" else "TURN_ON"
                actions.append((verb, ACTION_SERVICE_MAP[verb], {}))
            elif granularity == "compact":
                actions.append(("TURN_ON", "turn_on", {}))
                actions.append(("TURN_OFF", "turn_off", {}))
            else:
                actions.append(("TURN_ON", "turn_on", {}))
                actions.append(("TURN_OFF", "turn_off", {}))
                actions.append(("TOGGLE", "toggle", {}))

        for verb, service, extra in actions:
            choice = (
                verb
                if verb.startswith("EXECUTE ")
                else f"{verb} {entity_id}{label_suffix}"
            )
            meta = {
                "domain": domain,
                "service": service,
                "entity_id": entity_id,
                **extra,
            }
            candidates.append((score, choice, meta))

    candidates.sort(key=lambda item: (-item[0], item[1]))
    budget = max(1, max_choices - 1)
    selected = candidates[:budget]

    choices = ["CHAT"] + [c[1] for c in selected]
    action_map: dict[str, dict[str, Any]] = {"CHAT": {"domain": "chat"}}
    for _, choice_str, meta in selected:
        action_map[choice_str] = meta
    return choices, action_map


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
    if raw in choices:
        return raw
    raw_lower = raw.lower()
    for c in choices:
        if c.lower() == raw_lower or c.lower() in raw_lower:
            return c
    return "CHAT"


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

    sys1_prompt = sys1_tpl.format(room=room_ctx, device=device_ctx, time=now_str)
    sys2_prompt = sys2_tpl.format(room=room_ctx, device=device_ctx, time=now_str)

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
    service = str(action_data.get("service", ""))
    entity_id = action_data.get("entity_id")

    action_state: dict[str, Any] = {
        "status": "skipped",
        "message": "User asked a general question.",
    }

    if domain == "weather" and entity_id:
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
            action_state = {
                "status": "success",
                "current": weather_state.state if weather_state else "unknown",
                "attributes": dict(weather_state.attributes) if weather_state else {},
                "daily_forecasts": daily_forecasts,
                "hourly_forecasts": hourly_forecasts,
            }
        except Exception as err:  # noqa: BLE001
            LOGGER.warning("Weather fetch failed for %s: %s", entity_id, err)
            action_state = {"status": "error", "message": str(err)}
    elif domain == "script" and action_data.get("script_template") and entity_id:
        script_tpl = action_data["script_template"]
        param_prompt = (
            f'Room: "{room_ctx}"\nDevice: "{device_ctx}"\n'
            f'User Command: "{user_input.text}"\n'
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
            cleaned = re.sub(r"^```(?:json)?|```$", "", raw_params.strip()).strip()
            svc_vars = json.loads(cleaned) if cleaned else {}
            if not isinstance(svc_vars, dict):
                svc_vars = {}
            svc_name = entity_id.split(".", 1)[1]
            await hass.services.async_call("script", svc_name, svc_vars, blocking=True)
            action_state = {
                "status": "success",
                "action": f"script.{svc_name}",
                "variables": svc_vars,
            }
        except Exception as err:  # noqa: BLE001
            LOGGER.warning("Parameterized script %s failed: %s", entity_id, err)
            action_state = {"status": "error", "message": str(err)}
    elif domain != "chat" and domain and service and entity_id:
        target_state = hass.states.get(entity_id)
        if target_state is None or target_state.state in ("unavailable", "unknown"):
            action_state = {
                "status": "error",
                "message": f"Target entity {entity_id} is unavailable.",
            }
            LOGGER.warning("Skipping service call; %s is unavailable", entity_id)
        else:
            service_data: dict[str, Any] = {"entity_id": entity_id}
            if domain == "light":
                light_attrs = extract_light_attributes(user_input.text, target_state)
                if light_attrs:
                    if service == "turn_off" and not re.search(
                        r"\boff\b", user_input.text.lower()
                    ):
                        service = "turn_on"
                    if service == "turn_on":
                        service_data.update(light_attrs)
            try:
                await hass.services.async_call(
                    domain, service, service_data, blocking=True
                )
                action_state = {"status": "success", "action": f"{service} {entity_id}"}
            except Exception as err:  # noqa: BLE001
                LOGGER.warning(
                    "Service call %s.%s failed for %s: %s",
                    domain,
                    service,
                    entity_id,
                    err,
                )
                action_state = {"status": "error", "message": str(err)}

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
                assistant=conversation.DOMAIN,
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

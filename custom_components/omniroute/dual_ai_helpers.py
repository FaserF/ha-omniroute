"""Helper utilities and choice builders for the System 1 & 2 Dual-AI engine."""

from __future__ import annotations

import json
import re
import uuid
from typing import Any

from homeassistant.components import conversation
from homeassistant.core import HomeAssistant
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
    llm,
)
from homeassistant.helpers import (
    service as service_helper,
)

from .const import LOGGER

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


from .omniroute_spec_helpers import (
    TTLLRUCache,
    strip_think_tags,
)

strip_thinking = strip_think_tags
_SYS1_TRIAGE_CACHE = TTLLRUCache(max_entries=128, default_ttl_seconds=60.0)


def get_triage_cache() -> TTLLRUCache:
    """Return shared lightweight TTL cache for idempotent System 1 prompt triage."""
    return _SYS1_TRIAGE_CACHE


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


def format_llm_tools(llm_api: llm.APIInstance) -> list[dict[str, Any]]:
    """Convert Home Assistant llm.Tool list into OpenAI function schemas."""
    probatio_mod: Any
    try:
        import probatio as probatio_mod
    except ImportError:
        probatio_mod = None

    unsupported_keys = {"oneOf", "anyOf", "allOf"}
    formatted: list[dict[str, Any]] = []
    for tool in llm_api.tools:
        if probatio_mod is not None:
            schema = probatio_mod.to_openapi(
                tool.parameters,
                custom_serializer=llm_api.custom_serializer,
                openapi_version="3.1.0",
            )
        elif isinstance(tool.parameters, dict):
            schema = dict(tool.parameters)
        else:
            schema = {"type": "object", "properties": {}}
        if isinstance(schema, dict):
            schema = {k: v for k, v in schema.items() if k not in unsupported_keys}
        func_def: dict[str, Any] = {"name": tool.name, "parameters": schema}
        if tool.description:
            func_def["description"] = tool.description
        formatted.append({"type": "function", "function": func_def})
    return formatted


async def execute_llm_tool(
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


def is_entity_exposed(hass: HomeAssistant, entity_id: str) -> bool:
    """Return True if entity is exposed to Home Assistant Assist."""
    try:
        from homeassistant.components.homeassistant.exposed_entities import (
            async_should_expose,
        )

        return bool(async_should_expose(hass, conversation.DOMAIN, entity_id))
    except Exception:  # noqa: BLE001
        return True


def _get_entity_area_name(
    ent_reg: Any, area_reg: Any, dev_reg: Any, entity_id: str
) -> str:
    """Resolve optional area name for an entity via entity or device registry."""
    try:
        ent_entry = ent_reg.async_get(entity_id)
        area_id = ent_entry.area_id if ent_entry else None
        if not area_id and ent_entry and ent_entry.device_id:
            dev_entry = dev_reg.async_get(ent_entry.device_id)
            area_id = dev_entry.area_id if dev_entry else None
        if area_id:
            area_obj = area_reg.async_get_area(area_id)
            if area_obj and area_obj.name:
                return str(area_obj.name)
    except Exception as err:  # noqa: BLE001
        LOGGER.debug("Area lookup failed for %s: %s", entity_id, err)
    return ""


def _build_entity_actions(
    domain: str,
    entity_id: str,
    state_value: str,
    granularity: str,
    label_suffix: str,
    script_descriptions: dict[str, Any],
) -> list[tuple[str, str, dict[str, Any]]]:
    """Generate (verb_or_choice, service, extra) tuples for one entity."""
    if domain == "weather":
        return [("GET_WEATHER", "get_forecasts", {})]
    if domain == "script":
        svc_name = entity_id.split(".", 1)[1]
        fields = (script_descriptions.get(svc_name) or {}).get("fields") or {}
        if fields:
            template_obj = dict.fromkeys(fields, "")
            return [
                (
                    f"EXECUTE {entity_id}{label_suffix} params={json.dumps(template_obj)}",
                    "turn_on",
                    {"script_template": template_obj},
                )
            ]
        return [("EXECUTE", "turn_on", {})]
    if domain == "scene":
        return [("EXECUTE", "turn_on", {})]
    if domain == "cover":
        if granularity == "state_aware":
            verb = "CLOSE" if state_value == "open" else "OPEN"
            return [(verb, ACTION_SERVICE_MAP[verb], {})]
        return [("OPEN", "open_cover", {}), ("CLOSE", "close_cover", {})]
    if granularity == "state_aware":
        verb = "TURN_OFF" if state_value == "on" else "TURN_ON"
        return [(verb, ACTION_SERVICE_MAP[verb], {})]
    if granularity == "compact":
        return [("TURN_ON", "turn_on", {}), ("TURN_OFF", "turn_off", {})]
    return [
        ("TURN_ON", "turn_on", {}),
        ("TURN_OFF", "turn_off", {}),
        ("TOGGLE", "toggle", {}),
    ]


async def build_choices(
    hass: HomeAssistant,
    user_text: str,
    room_context: str,
    exposed_only: bool,
    granularity: str,
    max_choices: int,
    exposed_fn: Any = None,
    er_mod: Any = None,
    ar_mod: Any = None,
    dr_mod: Any = None,
    service_mod: Any = None,
) -> tuple[list[str], dict[str, dict[str, Any]]]:
    """Build prioritized action choices and metadata map capped at max_choices."""
    query_words = {
        w
        for w in re.findall(r"[a-z0-9]+", normalize_text(user_text).lower())
        if len(w) >= 2
    }
    ent_reg = (er_mod or er).async_get(hass)
    area_reg = (ar_mod or ar).async_get(hass)
    dev_reg = (dr_mod or dr).async_get(hass)
    check_exposed = exposed_fn or is_entity_exposed
    svc_helper = service_mod or service_helper

    script_descriptions: dict[str, Any] = {}
    try:
        all_descs = await svc_helper.async_get_all_descriptions(hass)
        script_descriptions = all_descs.get("script", {}) or {}
    except Exception as err:  # noqa: BLE001
        LOGGER.debug("Could not fetch script descriptions: %s", err)

    candidates: list[tuple[int, str, dict[str, Any]]] = []

    for state in hass.states.async_all():
        entity_id = state.entity_id
        domain = entity_id.split(".", 1)[0]
        if domain not in VALID_DOMAINS or state.state in ("unavailable", "unknown"):
            continue

        is_exposed = check_exposed(hass, entity_id)
        if exposed_only and not is_exposed:
            continue

        friendly = normalize_text(state.attributes.get("friendly_name") or entity_id)
        area_name = _get_entity_area_name(ent_reg, area_reg, dev_reg, entity_id)
        label_suffix = f" ({friendly} - {area_name})" if area_name else f" ({friendly})"

        score = 100 if is_exposed else 0
        searchable = f"{entity_id} {friendly} {area_name}".lower()
        for w in query_words:
            if w in searchable:
                score += 30
        if area_name and room_context.lower() == area_name.lower():
            score += 20

        actions = _build_entity_actions(
            domain,
            entity_id,
            str(state.state),
            granularity,
            label_suffix,
            script_descriptions,
        )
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
    selected = candidates[: max(1, max_choices - 1)]

    choices = ["CHAT"] + [c[1] for c in selected]
    action_map: dict[str, dict[str, Any]] = {"CHAT": {"domain": "chat"}}
    for _, choice_str, meta in selected:
        action_map[choice_str] = meta
    return choices, action_map

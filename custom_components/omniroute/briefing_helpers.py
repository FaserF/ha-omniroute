"""Extracted helper functions (helpers) for briefing."""

from __future__ import annotations

import hashlib
import json
import logging
import re
from datetime import UTC, datetime
from typing import Any

from homeassistant.core import HomeAssistant

try:
    from homeassistant.components.http import HomeAssistantView
except (ImportError, AttributeError):  # pragma: no cover - lightweight test mocks

    class HomeAssistantView:  # type: ignore[no-redef]
        """Fallback base class when homeassistant.components.http is mocked."""

        url: str = ""
        name: str = ""
        requires_auth: bool = True


from .const import (  # noqa: E402
    DEFAULT_BRIEFING_INCLUDE_DOMAINS,
    DEFAULT_BRIEFING_MAX_ENTITIES,
)

_LOGGER = logging.getLogger(__name__)
VALID_PRIORITIES = frozenset({"ok", "info", "warn", "critical"})
_NOISY_STATES = frozenset({"unavailable", "unknown", "none", ""})
_HABIT_STORE_VERSION = 1
_HABIT_STORE_KEY = "omniroute_briefing_habits"
_FENCE_RE = re.compile(r"^\s*```(?:json)?\s*|\s*```\s*$", re.IGNORECASE)
from .briefing import (  # noqa: E402
    _get_entity_registry,
    _hidden_group_members,
    _is_entity_visible,
    _normalize_text,
)


def collect_home_context(
    hass: HomeAssistant,
    *,
    domains: list[str] | None = None,
    max_entities: int = DEFAULT_BRIEFING_MAX_ENTITIES,
) -> dict[str, Any]:
    """Build a compact, live-only Home Assistant context snapshot."""
    allowed_domains = set(domains or DEFAULT_BRIEFING_INCLUDE_DOMAINS)
    ent_reg = _get_entity_registry(hass)
    all_states = list(hass.states.async_all())
    suppressed_members = _hidden_group_members(all_states, ent_reg)
    now = datetime.now(UTC)
    context: dict[str, Any] = {
        "timestamp_utc": now.strftime("%Y-%m-%dT%H:%MZ"),
        "weekday": now.strftime("%A"),
        "hour_utc": now.hour,
        "lights_on": [],
        "open_covers": [],
        "active_media": [],
        "active_alerts": [],
        "weather": None,
        "sun": None,
        "people_home": [],
        "key_sensors": {},
        "offline_count": 0,
        "entities_processed": 0,
    }

    processed = 0
    for state in all_states:
        eid = state.entity_id
        dom = eid.split(".", 1)[0]
        if dom not in allowed_domains:
            continue
        if not _is_entity_visible(ent_reg, eid):
            continue
        if dom == "light" and eid in suppressed_members:
            continue
        st = str(state.state)
        if st.lower() in _NOISY_STATES:
            context["offline_count"] += 1
            continue

        attrs: dict[str, Any] = dict(state.attributes or {})
        name = str(attrs.get("friendly_name") or eid)

        if dom == "weather" and context["weather"] is None:
            context["weather"] = {
                "entity_id": eid,
                "state": st,
                "temperature": attrs.get("temperature"),
                "humidity": attrs.get("humidity"),
            }
            processed += 1
        elif dom == "sun" and context["sun"] is None:
            context["sun"] = st
            processed += 1
        elif dom == "light" and st == "on":
            context["lights_on"].append({"entity_id": eid, "name": name})
            processed += 1
        elif dom == "cover" and st in ("open", "opening"):
            context["open_covers"].append({"entity_id": eid, "name": name})
            processed += 1
        elif dom == "media_player" and st in ("playing", "paused"):
            context["active_media"].append(
                {
                    "entity_id": eid,
                    "name": name,
                    "state": st,
                    "title": attrs.get("media_title"),
                }
            )
            processed += 1
        elif dom == "person" and st == "home":
            context["people_home"].append(name)
            processed += 1
        elif dom == "binary_sensor":
            dc = str(attrs.get("device_class") or "")
            if st == "on" and dc in ("problem", "safety", "smoke", "moisture", "gas"):
                context["active_alerts"].append(
                    {"entity_id": eid, "name": name, "device_class": dc}
                )
                processed += 1
        elif dom == "sensor" and len(context["key_sensors"]) < max(
            5, max_entities // 2
        ):
            dc = str(attrs.get("device_class") or "")
            unit = attrs.get("unit_of_measurement")
            if dc in ("power", "energy", "battery") or any(
                k in eid
                for k in (
                    "departure",
                    "leave_now_alarm",
                    "precipitation_probability",
                    "warning_level",
                    "shellypro3em",
                    "washing_machine",
                    "abholung",
                    "coal_lighter",
                )
            ):
                context["key_sensors"][eid] = f"{st} {unit}".strip() if unit else st
                processed += 1

        if processed >= max_entities:
            break

    context["entities_processed"] = processed
    return context


def compute_context_hash(context: dict[str, Any]) -> str:
    """Compute a stable short hash ignoring timestamp noise."""
    stable = {k: v for k, v in context.items() if k != "timestamp_utc"}
    raw = json.dumps(stable, sort_keys=True, ensure_ascii=False, default=str)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def build_briefing_messages(
    context: dict[str, Any],
    *,
    language: str = "de",
    custom_focus: str = "",
    habits: dict[str, Any] | None = None,
) -> list[dict[str, str]]:
    """Build system + user messages requesting a strict JSON smart briefing."""
    lang_label = "German (de)" if language == "de" else f"language '{language}'"
    focus_line = (
        f"\nUser focus instructions: {custom_focus.strip()}"
        if custom_focus.strip()
        else ""
    )
    habit_line = ""
    if habits:
        top_hours = habits.get("top_hours") or []
        top_actions = habits.get("top_actions") or []
        if top_hours or top_actions:
            habit_line = (
                f"\nLearned user habits: peak_hours={top_hours}, "
                f"frequent_actions={top_actions}."
            )

    system_prompt = (
        "You are an intelligent Home Assistant briefing engine. "
        f"Respond ONLY with valid JSON in {lang_label}, no markdown fences or extra prose. "
        "Required keys:\n"
        '- "headline": short status line (<= 60 chars)\n'
        '- "summary": 1-2 concise helpful sentences based strictly on live context\n'
        '- "priority": one of "ok", "info", "warn", "critical"\n'
        '- "suggested_actions": list (max 4) of {"title", "entity_id", "action", "reason"}\n'
        '- "anomalies": list (max 4) of {"title", "entity_id", "severity", "detail"}\n'
        "Never invent entity IDs not present in the context JSON. "
        "Include concrete values (minutes, °C, %, Watts) in 'summary', 'reason', and 'detail' whenever available in context. "
        "Never repeat 'title' verbatim in 'detail' or 'reason'; leave 'detail' empty if it adds no extra information. "
        "Never use the same generic phrase (e.g. 'Es ist dunkel.') as 'reason' for multiple actions."
        f"{focus_line}{habit_line}"
    )
    user_prompt = json.dumps(context, ensure_ascii=False, default=str)
    return [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]


def _sanitize_actions(
    raw_actions: Any,
    *,
    ent_reg: Any | None = None,
    suppressed_members: set[str] | None = None,
) -> list[dict[str, Any]]:
    """Filter hidden/disabled/child-group entities and deduplicate suggested actions."""
    if not isinstance(raw_actions, list):
        return []
    suppressed = suppressed_members or set()
    cleaned: list[dict[str, Any]] = []
    seen_eids: set[str] = set()
    for item in raw_actions:
        if not isinstance(item, dict):
            continue
        eid = str(item.get("entity_id") or "").strip()
        eid_key = eid.lower()
        if eid and (not _is_entity_visible(ent_reg, eid) or eid in suppressed):
            continue
        if eid_key and eid_key in seen_eids:
            continue
        if eid_key:
            seen_eids.add(eid_key)
        entry = dict(item)
        if _normalize_text(entry.get("reason")) == _normalize_text(entry.get("title")):
            entry["reason"] = ""
        cleaned.append(entry)
        if len(cleaned) >= 4:
            break
    return cleaned


def _sanitize_anomalies(
    raw_anomalies: Any,
    *,
    ent_reg: Any | None = None,
) -> list[dict[str, Any]]:
    """Filter hidden/disabled entities, deduplicate, and strip redundant detail text."""
    if not isinstance(raw_anomalies, list):
        return []
    cleaned: list[dict[str, Any]] = []
    seen_keys: set[str] = set()
    for item in raw_anomalies:
        if not isinstance(item, dict):
            continue
        eid = str(item.get("entity_id") or "").strip()
        if eid and not _is_entity_visible(ent_reg, eid):
            continue
        title = str(item.get("title") or "").strip()
        dedup_key = eid.lower() or _normalize_text(title)
        if dedup_key and dedup_key in seen_keys:
            continue
        if dedup_key:
            seen_keys.add(dedup_key)
        entry = dict(item)
        norm_title = _normalize_text(title)
        norm_detail = _normalize_text(entry.get("detail"))
        if norm_detail == norm_title or (
            norm_title
            and norm_detail.startswith(norm_title)
            and len(norm_detail) - len(norm_title) < 12
        ):
            entry["detail"] = ""
        cleaned.append(entry)
        if len(cleaned) >= 4:
            break
    return cleaned


def parse_briefing_response(raw_text: str) -> dict[str, Any]:
    """Parse model output into a validated briefing dictionary."""
    cleaned = _FENCE_RE.sub("", (raw_text or "").strip()).strip()
    parsed: dict[str, Any] = {}
    try:
        data = json.loads(cleaned)
        if isinstance(data, dict):
            parsed = data
    except (json.JSONDecodeError, TypeError):
        # Extract JSON object if wrapped in stray text
        match = re.search(r"\{.*\}", cleaned, re.DOTALL)
        if match:
            try:
                data = json.loads(match.group(0))
                if isinstance(data, dict):
                    parsed = data
            except (json.JSONDecodeError, TypeError):
                parsed = {}

    priority = str(parsed.get("priority") or "info").lower()
    if priority not in VALID_PRIORITIES:
        priority = "info"

    headline = str(parsed.get("headline") or "").strip()
    summary = str(parsed.get("summary") or "").strip()
    if not headline:
        headline = (cleaned[:60] if cleaned else "Home status ready").strip()
    if not summary:
        summary = cleaned[:280] if cleaned else headline

    return {
        "headline": headline[:80],
        "summary": summary[:400],
        "priority": priority,
        "suggested_actions": _sanitize_actions(parsed.get("suggested_actions")),
        "anomalies": _sanitize_anomalies(parsed.get("anomalies")),
    }


from .briefing_manager import (  # noqa: E402,I001
    HomeBriefingManager as HomeBriefingManager,
    OmniRouteBriefingTouchView as OmniRouteBriefingTouchView,
    async_generate_home_briefing as async_generate_home_briefing,
)

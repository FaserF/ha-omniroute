"""Smart Briefing, Context Action Recommender & Anomaly Engine for OmniRoute."""

from __future__ import annotations

import hashlib
import json
import logging
import re
from datetime import UTC, datetime, timedelta
from typing import Any

from aiohttp import web
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.storage import Store

try:
    from homeassistant.components.http import HomeAssistantView
except ImportError, AttributeError:  # pragma: no cover - lightweight test mocks

    class HomeAssistantView:  # type: ignore[no-redef]
        """Fallback base class when homeassistant.components.http is mocked."""

        url: str = ""
        name: str = ""
        requires_auth: bool = True


from .client import OmniRouteClient
from .const import (
    CONF_BRIEFING_COOLDOWN_MINUTES,
    CONF_BRIEFING_CUSTOM_FOCUS,
    CONF_BRIEFING_ENABLED,
    CONF_BRIEFING_HABIT_LEARNING,
    CONF_BRIEFING_INCLUDE_DOMAINS,
    CONF_BRIEFING_LANGUAGE,
    CONF_BRIEFING_MAX_ENTITIES,
    CONF_BRIEFING_MODE,
    CONF_BRIEFING_MODEL,
    DATA_BRIEFING_MANAGER,
    DATA_BRIEFING_SENSOR,
    DATA_CLIENT,
    DEFAULT_BRIEFING_COOLDOWN_MINUTES,
    DEFAULT_BRIEFING_CUSTOM_FOCUS,
    DEFAULT_BRIEFING_ENABLED,
    DEFAULT_BRIEFING_HABIT_LEARNING,
    DEFAULT_BRIEFING_INCLUDE_DOMAINS,
    DEFAULT_BRIEFING_LANGUAGE,
    DEFAULT_BRIEFING_MAX_ENTITIES,
    DEFAULT_BRIEFING_MODE,
    DEFAULT_BRIEFING_MODEL,
    DOMAIN,
)

_LOGGER = logging.getLogger(__name__)

VALID_PRIORITIES = frozenset({"ok", "info", "warn", "critical"})
_NOISY_STATES = frozenset({"unavailable", "unknown", "none", ""})
_HABIT_STORE_VERSION = 1
_HABIT_STORE_KEY = "omniroute_briefing_habits"
_FENCE_RE = re.compile(r"^\s*```(?:json)?\s*|\s*```\s*$", re.IGNORECASE)


def _get_entry_options(hass: HomeAssistant, entry_id: str) -> dict[str, Any]:
    """Read merged options for a config entry."""
    entry = hass.config_entries.async_get_entry(entry_id)
    if entry is None:
        return {}
    return dict(entry.options)


def _resolve_language(hass: HomeAssistant, configured: str) -> str:
    """Resolve effective briefing language from config or HA system language."""
    lang = (configured or DEFAULT_BRIEFING_LANGUAGE).strip().lower()
    if lang and lang != "auto":
        return lang
    ha_lang = getattr(hass.config, "language", None) or "en"
    return str(ha_lang).split("-")[0].lower()


def _normalize_text(val: Any) -> str:
    """Normalize text for duplicate suppression (case/punctuation-insensitive)."""
    return re.sub(r"[\s.!?,:;]+$", "", str(val or "").strip().lower()).strip()


def _get_entity_registry(hass: HomeAssistant) -> Any | None:
    """Return HA EntityRegistry if initialized without mutating lightweight mocks."""
    data = getattr(hass, "data", None)
    if not isinstance(data, dict):
        return None
    reg = data.get("entity_registry")
    if reg is not None and callable(getattr(reg, "async_get", None)):
        return reg
    return None


def _is_entity_visible(ent_reg: Any | None, entity_id: str) -> bool:
    """Return False when entity is hidden or disabled in the Entity Registry."""
    if ent_reg is None:
        return True
    entry = ent_reg.async_get(entity_id)
    if entry is None:
        return True
    return not (
        getattr(entry, "hidden_by", None) or getattr(entry, "disabled_by", None)
    )


def _collect_group_members(all_states: list[Any]) -> dict[str, set[str]]:
    """Map light/switch group entity_ids to their member entity_ids."""
    groups: dict[str, set[str]] = {}
    for state in all_states:
        eid = getattr(state, "entity_id", "")
        attrs = getattr(state, "attributes", None) or {}
        members = attrs.get("entity_id")
        if isinstance(members, (list, tuple, set)) and members:
            member_ids = {str(m) for m in members if isinstance(m, str)}
            if member_ids:
                groups[eid] = member_ids
    return groups


def _hidden_group_members(all_states: list[Any], ent_reg: Any | None) -> set[str]:
    """Return member entity_ids that should be suppressed in favor of a visible parent group."""
    suppressed: set[str] = set()
    groups = _collect_group_members(all_states)
    for group_eid, members in groups.items():
        if _is_entity_visible(ent_reg, group_eid):
            suppressed.update(members)
    return suppressed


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
    except json.JSONDecodeError, TypeError:
        # Extract JSON object if wrapped in stray text
        match = re.search(r"\{.*\}", cleaned, re.DOTALL)
        if match:
            try:
                data = json.loads(match.group(0))
                if isinstance(data, dict):
                    parsed = data
            except json.JSONDecodeError, TypeError:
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


class HomeBriefingManager:
    """Tracks briefing cache, cooldowns, and privacy-local usage habit learning."""

    def __init__(self, hass: HomeAssistant, entry_id: str) -> None:
        self.hass = hass
        self.entry_id = entry_id
        self._store: Store[dict[str, Any]] = Store(
            hass, _HABIT_STORE_VERSION, f"{_HABIT_STORE_KEY}_{entry_id}"
        )
        self._habits: dict[str, Any] = {"hourly_opens": {}, "actions": {}}
        self._loaded = False
        self.last_generated_at: datetime | None = None
        self.last_context_hash: str | None = None
        self.last_result: dict[str, Any] | None = None

    async def async_load(self) -> None:
        """Load persisted habit counters from local HA storage."""
        if self._loaded:
            return
        stored = await self._store.async_load()
        if isinstance(stored, dict):
            self._habits["hourly_opens"] = dict(stored.get("hourly_opens") or {})
            self._habits["actions"] = dict(stored.get("actions") or {})
        self._loaded = True

    async def async_record_open(self, *, now: datetime | None = None) -> None:
        """Record a UI open timestamp for habit learning (local only)."""
        await self.async_load()
        ts = now or datetime.now(UTC)
        bucket = f"{ts.weekday()}-{ts.hour:02d}"
        opens = self._habits["hourly_opens"]
        opens[bucket] = int(opens.get(bucket, 0)) + 1
        await self._store.async_save(self._habits)

    async def async_record_action(self, entity_id: str) -> None:
        """Record a frequently used entity action for habit-aware ranking."""
        await self.async_load()
        actions = self._habits["actions"]
        actions[entity_id] = int(actions.get(entity_id, 0)) + 1
        await self._store.async_save(self._habits)

    def get_habit_summary(self) -> dict[str, Any]:
        """Return compact habit summary for LLM personalization."""
        opens = self._habits.get("hourly_opens") or {}
        top_hours = sorted(opens.items(), key=lambda kv: kv[1], reverse=True)[:3]
        actions = self._habits.get("actions") or {}
        top_actions = sorted(actions.items(), key=lambda kv: kv[1], reverse=True)[:5]
        return {
            "top_hours": [k for k, _ in top_hours],
            "top_actions": [k for k, _ in top_actions],
        }

    def is_habit_window(self, *, now: datetime | None = None) -> bool:
        """Return True when current weekday/hour is in the user's learned peak windows."""
        opens = self._habits.get("hourly_opens") or {}
        if not opens:
            return False
        ts = now or datetime.now(UTC)
        bucket = f"{ts.weekday()}-{ts.hour:02d}"
        count = int(opens.get(bucket, 0))
        if count < 2:
            return False
        avg = sum(int(v) for v in opens.values()) / max(1, len(opens))
        return count >= avg

    def is_cooldown_expired(
        self, cooldown_minutes: int, *, now: datetime | None = None
    ) -> bool:
        """Check whether enough time has elapsed since the last generated briefing."""
        if self.last_generated_at is None:
            return True
        ts = now or datetime.now(UTC)
        return (ts - self.last_generated_at) >= timedelta(
            minutes=max(1, cooldown_minutes)
        )

    async def async_maybe_refresh_on_ui_open(
        self, *, now: datetime | None = None
    ) -> dict[str, Any] | None:
        """Called when the HA UI is opened; refreshes strictly per options & cooldown."""
        opts = _get_entry_options(self.hass, self.entry_id)
        if not opts.get(CONF_BRIEFING_ENABLED, DEFAULT_BRIEFING_ENABLED):
            return None

        mode = str(opts.get(CONF_BRIEFING_MODE, DEFAULT_BRIEFING_MODE))
        habit_on = bool(
            opts.get(CONF_BRIEFING_HABIT_LEARNING, DEFAULT_BRIEFING_HABIT_LEARNING)
        )
        cooldown = int(
            opts.get(CONF_BRIEFING_COOLDOWN_MINUTES, DEFAULT_BRIEFING_COOLDOWN_MINUTES)
        )

        if habit_on:
            await self.async_record_open(now=now)

        if mode == "manual":
            return None
        if not self.is_cooldown_expired(cooldown, now=now):
            return None
        if mode == "smart_habit" and not self.is_habit_window(now=now):
            return None

        return await async_generate_home_briefing(
            self.hass, self.entry_id, force=False, now=now
        )


async def async_generate_home_briefing(
    hass: HomeAssistant,
    entry_id: str | None = None,
    *,
    model: str | None = None,
    language: str | None = None,
    custom_focus: str | None = None,
    force: bool = False,
    max_entities: int | None = None,
    now: datetime | None = None,
) -> dict[str, Any]:
    """Generate (or return cached) OmniRoute Home Briefing and update sensor."""
    if entry_id is None:
        entries = hass.config_entries.async_entries(DOMAIN)
        if not entries:
            raise HomeAssistantError("No OmniRoute config entries configured")
        entry_id = entries[0].entry_id

    data = hass.data.get(DOMAIN, {}).get(entry_id, {})
    client: OmniRouteClient | None = data.get(DATA_CLIENT)
    if not client:
        raise HomeAssistantError("OmniRoute client is not ready")

    opts = _get_entry_options(hass, entry_id)
    eff_model = model or str(opts.get(CONF_BRIEFING_MODEL, DEFAULT_BRIEFING_MODEL))
    eff_lang = _resolve_language(
        hass,
        language or str(opts.get(CONF_BRIEFING_LANGUAGE, DEFAULT_BRIEFING_LANGUAGE)),
    )
    eff_focus = (
        custom_focus
        if custom_focus is not None
        else str(opts.get(CONF_BRIEFING_CUSTOM_FOCUS, DEFAULT_BRIEFING_CUSTOM_FOCUS))
    )
    eff_max = int(
        max_entities
        or opts.get(CONF_BRIEFING_MAX_ENTITIES, DEFAULT_BRIEFING_MAX_ENTITIES)
    )
    eff_domains = (
        opts.get(CONF_BRIEFING_INCLUDE_DOMAINS) or DEFAULT_BRIEFING_INCLUDE_DOMAINS
    )
    habit_on = bool(
        opts.get(CONF_BRIEFING_HABIT_LEARNING, DEFAULT_BRIEFING_HABIT_LEARNING)
    )

    manager: HomeBriefingManager | None = data.get(DATA_BRIEFING_MANAGER)
    if manager is not None:
        await manager.async_load()

    context = collect_home_context(
        hass, domains=list(eff_domains), max_entities=eff_max
    )
    ctx_hash = compute_context_hash(context)

    if (
        not force
        and manager is not None
        and manager.last_result is not None
        and manager.last_context_hash == ctx_hash
    ):
        cached = dict(manager.last_result)
        cached["cached"] = True
        sensor = data.get(DATA_BRIEFING_SENSOR)
        if sensor is not None:
            sensor.set_briefing(cached)
        return cached

    habits = manager.get_habit_summary() if (manager is not None and habit_on) else None
    messages = build_briefing_messages(
        context,
        language=eff_lang,
        custom_focus=eff_focus,
        habits=habits,
    )
    resp = await client.async_chat_completion(
        messages=messages,
        model=eff_model,
        temperature=0.2,
        max_tokens=700,
    )
    choices = resp.get("choices") or []
    raw_content = ""
    if (
        choices
        and isinstance(choices[0], dict)
        and isinstance(choices[0].get("message"), dict)
    ):
        raw_content = str(choices[0]["message"].get("content") or "")

    ts = now or datetime.now(UTC)
    ent_reg = _get_entity_registry(hass)
    suppressed_members = _hidden_group_members(list(hass.states.async_all()), ent_reg)
    parsed = parse_briefing_response(raw_content)
    parsed["suggested_actions"] = _sanitize_actions(
        parsed["suggested_actions"],
        ent_reg=ent_reg,
        suppressed_members=suppressed_members,
    )
    parsed["anomalies"] = _sanitize_anomalies(
        parsed["anomalies"],
        ent_reg=ent_reg,
    )
    result = {
        **parsed,
        "generated_at": ts.isoformat(),
        "model": eff_model,
        "language": eff_lang,
        "context_hash": ctx_hash,
        "cached": False,
        "entities_processed_count": context["entities_processed"],
        "offline_count": context["offline_count"],
    }

    if manager is not None:
        manager.last_generated_at = ts
        manager.last_context_hash = ctx_hash
        manager.last_result = result

    sensor = data.get(DATA_BRIEFING_SENSOR)
    if sensor is not None:
        sensor.set_briefing(result)

    return result


class OmniRouteBriefingTouchView(HomeAssistantView):
    """Authenticated endpoint notifying OmniRoute that the HA UI was opened."""

    url = "/api/omniroute/briefing/touch"
    name = "api:omniroute:briefing:touch"
    requires_auth = True

    async def post(self, request: web.Request) -> web.Response:
        """Record UI open and trigger briefing refresh only if policy allows."""
        hass: HomeAssistant = request.app["hass"]
        entries = hass.config_entries.async_entries(DOMAIN)
        if not entries:
            return web.json_response({"triggered": False, "reason": "not_configured"})

        entry_id = entries[0].entry_id
        manager: HomeBriefingManager | None = (
            hass.data.get(DOMAIN, {}).get(entry_id, {}).get(DATA_BRIEFING_MANAGER)
        )
        if manager is None:
            return web.json_response({"triggered": False, "reason": "manager_missing"})

        try:
            result = await manager.async_maybe_refresh_on_ui_open()
        except Exception as err:  # noqa: BLE001
            _LOGGER.warning("Briefing UI-open refresh failed: %s", err)
            return web.json_response(
                {"triggered": False, "error": str(err)}, status=502
            )

        return web.json_response(
            {
                "triggered": result is not None,
                "cached": bool(result.get("cached")) if result else False,
                "headline": result.get("headline") if result else None,
            }
        )

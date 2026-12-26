"""Briefing manager, generator, and HTTP touch view for OmniRoute."""

from __future__ import annotations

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
except (ImportError, AttributeError):  # pragma: no cover - lightweight test mocks

    class HomeAssistantView:  # type: ignore[no-redef]
        """Fallback base class when homeassistant.components.http is mocked."""

        url: str = ""
        name: str = ""
        requires_auth: bool = True


from .briefing_pg import (  # noqa: E402
    async_load_habits_from_pg,
    async_sync_habits_to_pg,
    merge_habits,
    sanitize_habit_actions,
)
from .client import OmniRouteClient  # noqa: E402
from .const import (  # noqa: E402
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
from .briefing import (  # noqa: E402
    _get_entity_registry,
    _get_entry_options,
    _hidden_group_members,
    _resolve_language,
)
from .briefing_helpers import (  # noqa: E402
    _sanitize_actions,
    _sanitize_anomalies,
    build_briefing_messages,
    collect_home_context,
    compute_context_hash,
    parse_briefing_response,
)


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
        """Load persisted habit counters from local HA storage and optional PostgreSQL."""
        if self._loaded:
            return
        stored = await self._store.async_load()
        if isinstance(stored, dict):
            self._habits["hourly_opens"] = dict(stored.get("hourly_opens") or {})
            self._habits["actions"] = dict(stored.get("actions") or {})
        opts = _get_entry_options(self.hass, self.entry_id)
        remote = await async_load_habits_from_pg(
            self.entry_id, hass=self.hass, options=opts
        )
        if isinstance(remote, dict):
            merged = merge_habits(self._habits, remote)
            if merged != self._habits:
                self._habits = merged
                await self._store.async_save(self._habits)
        ent_reg = _get_entity_registry(self.hass)
        valid_ids = (
            set(getattr(ent_reg, "entities", {}).keys())
            if ent_reg is not None and isinstance(getattr(ent_reg, "entities", None), dict)
            else None
        )
        clean_actions = sanitize_habit_actions(
            self._habits.get("actions"), valid_entity_ids=valid_ids
        )
        if clean_actions != self._habits.get("actions"):
            self._habits["actions"] = clean_actions
            await self._store.async_save(self._habits)
        self._loaded = True

    async def async_record_open(self, *, now: datetime | None = None) -> None:
        """Record a UI open timestamp for habit learning (local + optional PostgreSQL)."""
        await self.async_load()
        ts = now or datetime.now(UTC)
        bucket = f"{ts.weekday()}-{ts.hour:02d}"
        opens = self._habits["hourly_opens"]
        opens[bucket] = int(opens.get(bucket, 0)) + 1
        await self._store.async_save(self._habits)
        opts = _get_entry_options(self.hass, self.entry_id)
        await async_sync_habits_to_pg(
            self.entry_id, self._habits, hass=self.hass, options=opts
        )

    async def async_record_action(self, entity_id: str) -> None:
        """Record a frequently used entity action for habit-aware ranking."""
        await self.async_load()
        clean = sanitize_habit_actions({entity_id: 1})
        if not clean:
            return
        safe_eid = next(iter(clean))
        actions = self._habits["actions"]
        actions[safe_eid] = int(actions.get(safe_eid, 0)) + 1
        await self._store.async_save(self._habits)
        opts = _get_entry_options(self.hass, self.entry_id)
        await async_sync_habits_to_pg(
            self.entry_id, self._habits, hass=self.hass, options=opts
        )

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

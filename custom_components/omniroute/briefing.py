"""Smart Briefing, Context Action Recommender & Anomaly Engine for OmniRoute."""

from __future__ import annotations

import logging
import re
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


from .const import (
    DEFAULT_BRIEFING_LANGUAGE,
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


from .briefing_helpers import (  # noqa: E402,F401,I001
    _sanitize_actions,
    _sanitize_anomalies,
    build_briefing_messages,
    collect_home_context,
    compute_context_hash,
    parse_briefing_response,
)
from .briefing_manager import (  # noqa: E402,I001
    HomeBriefingManager as HomeBriefingManager,
    OmniRouteBriefingTouchView as OmniRouteBriefingTouchView,
    async_generate_home_briefing as async_generate_home_briefing,
)

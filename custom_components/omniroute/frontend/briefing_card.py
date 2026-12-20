"""Serve and register the native OmniRoute Briefing Lovelace card."""

from __future__ import annotations

import hashlib
from pathlib import Path
from typing import TYPE_CHECKING, Final

from homeassistant.core import callback

if TYPE_CHECKING:
    from homeassistant.core import CALLBACK_TYPE, HomeAssistant

CARD_FILENAME: Final = "omniroute-briefing-card.js"
CARD_STATIC_DIR: Final = Path(__file__).resolve().parent.parent / "static" / "dashboard"
CARD_STATIC_URL: Final = "/api/omniroute/dashboard"
DATA_CARD_SERVED: Final = "omniroute_briefing_card_served"


def _card_url() -> str | None:
    card_path = CARD_STATIC_DIR / CARD_FILENAME
    if not card_path.is_file():
        return None
    digest = hashlib.sha256(card_path.read_bytes()).hexdigest()[:12]
    return f"{CARD_STATIC_URL}/{CARD_FILENAME}?v={digest}"


async def async_setup_briefing_card(hass: HomeAssistant) -> CALLBACK_TYPE:
    """Register static path and auto-load omniroute-briefing-card.js if present."""

    @callback
    def _noop() -> None:
        return None

    components = getattr(getattr(hass, "config", None), "components", None)
    if (
        not isinstance(components, set)
        or "frontend" not in components
        or hass.http is None
    ):
        return _noop

    url = await hass.async_add_executor_job(_card_url)
    if url is None:
        return _noop

    if DATA_CARD_SERVED not in hass.data:
        from homeassistant.components.http import StaticPathConfig

        await hass.http.async_register_static_paths(
            [
                StaticPathConfig(
                    CARD_STATIC_URL, str(CARD_STATIC_DIR), cache_headers=True
                )
            ]
        )
        hass.data[DATA_CARD_SERVED] = True

    from homeassistant.components.frontend import add_extra_js_url, remove_extra_js_url

    add_extra_js_url(hass, url)

    @callback
    def _unload() -> None:
        remove_extra_js_url(hass, url)

    return _unload

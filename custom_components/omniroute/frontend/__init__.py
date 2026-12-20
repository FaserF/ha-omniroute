"""Frontend bootstrap for OmniRoute."""

from __future__ import annotations

from typing import TYPE_CHECKING

from .briefing_card import async_setup_briefing_card
from .panel import async_setup_panel

if TYPE_CHECKING:
    from homeassistant.core import CALLBACK_TYPE, HomeAssistant


async def async_setup_frontend(
    hass: HomeAssistant, *, show_in_sidebar: bool | None = None
) -> CALLBACK_TYPE:
    """Set up the OmniRoute custom panel and briefing Lovelace card."""
    unload_panel = await async_setup_panel(hass, show_in_sidebar=show_in_sidebar)
    unload_card = await async_setup_briefing_card(hass)

    def _unload() -> None:
        unload_card()
        unload_panel()

    return _unload

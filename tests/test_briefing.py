"""Unit tests for the OmniRoute Smart Briefing & Habit Engine."""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from custom_components.omniroute.briefing import (
    HomeBriefingManager,
    async_generate_home_briefing,
    build_briefing_messages,
    collect_home_context,
    compute_context_hash,
    parse_briefing_response,
)
from custom_components.omniroute.button import OmniRouteGenerateBriefingButton
from custom_components.omniroute.const import (
    CONF_BRIEFING_COOLDOWN_MINUTES,
    CONF_BRIEFING_ENABLED,
    CONF_BRIEFING_HABIT_LEARNING,
    CONF_BRIEFING_MODE,
    DATA_BRIEFING_MANAGER,
    DATA_BRIEFING_SENSOR,
    DATA_CLIENT,
    DOMAIN,
)
from custom_components.omniroute.sensor import OmniRouteHomeBriefingSensor


def _make_state(
    entity_id: str, state: str, attrs: dict | None = None
) -> SimpleNamespace:
    return SimpleNamespace(entity_id=entity_id, state=state, attributes=attrs or {})


def _make_hass(states: list[SimpleNamespace], options: dict | None = None) -> MagicMock:
    hass = MagicMock()
    hass.config.language = "de"
    hass.states.async_all.return_value = states
    entry = SimpleNamespace(entry_id="entry_1", options=options or {}, data={})
    hass.config_entries.async_entries.return_value = [entry]
    hass.config_entries.async_get_entry.return_value = entry
    hass.data = {DOMAIN: {}}
    return hass


def test_collect_home_context_filters_offline_and_groups_domains() -> None:
    hass = _make_hass(
        [
            _make_state("weather.home", "cloudy", {"temperature": 2.1, "humidity": 80}),
            _make_state("sun.sun", "below_horizon"),
            _make_state("light.living", "on", {"friendly_name": "Stehlampe"}),
            _make_state("light.dead", "unavailable", {"friendly_name": "Offline Lamp"}),
            _make_state("cover.wz", "open", {"friendly_name": "WZ Links"}),
            _make_state("person.fabian", "home", {"friendly_name": "Fabian"}),
            _make_state(
                "binary_sensor.delay",
                "on",
                {"friendly_name": "S-Bahn Delay", "device_class": "problem"},
            ),
            _make_state(
                "sensor.power",
                "420",
                {"device_class": "power", "unit_of_measurement": "W"},
            ),
        ]
    )

    ctx = collect_home_context(hass, max_entities=40)
    assert ctx["weather"]["temperature"] == 2.1
    assert ctx["sun"] == "below_horizon"
    assert len(ctx["lights_on"]) == 1
    assert len(ctx["open_covers"]) == 1
    assert ctx["people_home"] == ["Fabian"]
    assert len(ctx["active_alerts"]) == 1
    assert ctx["key_sensors"]["sensor.power"] == "420 W"
    assert ctx["offline_count"] == 1


def test_compute_context_hash_ignores_timestamp() -> None:
    a = {"timestamp_utc": "2026-12-20T08:00Z", "lights_on": ["a"]}
    b = {"timestamp_utc": "2026-12-20T09:00Z", "lights_on": ["a"]}
    c = {"timestamp_utc": "2026-12-20T09:00Z", "lights_on": ["b"]}
    assert compute_context_hash(a) == compute_context_hash(b)
    assert compute_context_hash(a) != compute_context_hash(c)


def test_parse_briefing_response_handles_fenced_and_malformed_json() -> None:
    raw = """```json
    {"headline":"Alles ruhig","summary":"2°C draußen, 1 Licht an.","priority":"ok",
     "suggested_actions":[{"title":"Rollladen zu","entity_id":"cover.wz","action":"close_cover","reason":"Dunkel"}],
     "anomalies":[]}
    ```"""
    parsed = parse_briefing_response(raw)
    assert parsed["headline"] == "Alles ruhig"
    assert parsed["priority"] == "ok"


def test_briefing_pg_dsn_precedence_and_sanitization(monkeypatch, tmp_path) -> None:
    from custom_components.omniroute import briefing_pg

    monkeypatch.setenv("POSTGRES_URL", "postgresql://env:pw@example.invalid/db")
    assert (
        briefing_pg.get_postgres_url(options={"postgres_url": "postgresql://opt:pw@example.invalid/db"})
        == "postgresql://opt:pw@example.invalid/db"
    )
    rt = tmp_path / ".storage" / "infisical_runtime_secrets.json"
    rt.parent.mkdir(parents=True)
    rt.write_text(json.dumps({"POSTGRES_URL": "postgresql://inf:pw@example.invalid/db"}), encoding="utf-8")
    hass = _make_hass([])
    hass.data["infisical"] = {}
    hass.config.path = lambda rel: str(tmp_path / rel)
    assert briefing_pg.get_postgres_url(hass=hass, entry_id="entry_1") == "postgresql://inf:pw@example.invalid/db"
    hass.config.path = lambda rel: str(tmp_path / "missing" / rel)
    assert briefing_pg.get_postgres_url(hass=hass, entry_id="entry_1") == "postgresql://env:pw@example.invalid/db"

    cleaned = briefing_pg.sanitize_habit_actions(
        {
            "light.living": 5,
            "sensor.user_at_example_com_status": 3,
            "sensor.old_name": 2,
            "sensor.deleted": 1,
        },
        valid_entity_ids={"light.living", "sensor.new_name"},
        rename_map={"sensor.old_name": "sensor.new_name"},
    )
    assert cleaned == {"light.living": 5, "sensor.new_name": 2}


@pytest.mark.asyncio
async def test_briefing_pg_psycopg2_fallback(monkeypatch) -> None:
    from custom_components.omniroute import briefing_pg

    calls: list[tuple] = []
    monkeypatch.setattr(briefing_pg, "asyncpg", None)
    monkeypatch.setattr(briefing_pg, "psycopg2", object())
    monkeypatch.setattr(briefing_pg, "_psycopg2_sync", lambda dsn, eid, js: calls.append((dsn, eid, js)) or True)
    monkeypatch.setattr(briefing_pg, "_psycopg2_load", lambda dsn, eid: {"hourly_opens": {"1-08": 3}, "actions": {"light.living": 2}})
    hass = _make_hass([])
    hass.async_add_executor_job = AsyncMock(side_effect=lambda fn, *a: fn(*a))
    opts = {"postgres_url": "postgresql://fb:pw@example.invalid/db"}
    assert await briefing_pg.async_sync_habits_to_pg("e1", {"hourly_opens": {}, "actions": {"light.living": 1, "sensor.a_at_b_de": 2}}, hass=hass, options=opts) is True
    assert len(calls) == 1 and "a_at_b_de" not in calls[0][2]
    loaded = await briefing_pg.async_load_habits_from_pg("e1", hass=hass, options=opts)
    assert loaded == {"hourly_opens": {"1-08": 3}, "actions": {"light.living": 2}}


def test_parse_briefing_response_suggested_actions_check() -> None:
    raw = """```json
    {"headline":"Alles ruhig","summary":"2°C draußen, 1 Licht an.","priority":"ok",
     "suggested_actions":[{"title":"Rollladen zu","entity_id":"cover.wz","action":"close_cover","reason":"Dunkel"}],
     "anomalies":[]}
    ```"""
    parsed = parse_briefing_response(raw)
    assert len(parsed["suggested_actions"]) == 1

    fallback = parse_briefing_response("Plain text fallback without json")
    assert fallback["priority"] == "info"
    assert "Plain text fallback" in fallback["headline"]


def test_build_briefing_messages_includes_focus_and_habits() -> None:
    msgs = build_briefing_messages(
        {"lights_on": []},
        language="de",
        custom_focus="Focus on S-Bahn",
        habits={"top_hours": ["0-08"], "top_actions": ["cover.wz"]},
    )
    assert "German (de)" in msgs[0]["content"]
    assert "Focus on S-Bahn" in msgs[0]["content"]
    assert "cover.wz" in msgs[0]["content"]


@pytest.mark.asyncio
async def test_generate_briefing_caches_unchanged_context_and_forces_refresh() -> None:
    hass = _make_hass(
        [_make_state("weather.home", "sunny", {"temperature": 5})],
        options={"briefing_model": "auto/fast", "briefing_language": "de"},
    )
    client = MagicMock()
    client.async_chat_completion = AsyncMock(
        return_value={
            "choices": [
                {
                    "message": {
                        "content": json.dumps(
                            {
                                "headline": "Sonnig und ruhig",
                                "summary": "Draußen 5°C, keine Störungen.",
                                "priority": "ok",
                                "suggested_actions": [],
                                "anomalies": [],
                            }
                        )
                    }
                }
            ]
        }
    )
    manager = HomeBriefingManager(hass, "entry_1")
    manager._store = MagicMock()
    manager._store.async_load = AsyncMock(return_value={})
    manager._store.async_save = AsyncMock()

    coordinator = MagicMock()
    coordinator.data = {"version": "1.0.3"}
    entry = hass.config_entries.async_get_entry("entry_1")
    sensor = OmniRouteHomeBriefingSensor(coordinator, entry)
    sensor.async_write_ha_state = MagicMock()

    hass.data[DOMAIN]["entry_1"] = {
        DATA_CLIENT: client,
        DATA_BRIEFING_MANAGER: manager,
        DATA_BRIEFING_SENSOR: sensor,
    }

    first = await async_generate_home_briefing(hass, "entry_1")
    assert first["cached"] is False
    assert first["headline"] == "Sonnig und ruhig"
    assert sensor.native_value == "Sonnig und ruhig"
    assert client.async_chat_completion.await_count == 1

    second = await async_generate_home_briefing(hass, "entry_1")
    assert second["cached"] is True
    assert client.async_chat_completion.await_count == 1

    third = await async_generate_home_briefing(hass, "entry_1", force=True)
    assert third["cached"] is False
    assert client.async_chat_completion.await_count == 2


@pytest.mark.asyncio
async def test_ui_open_respects_mode_cooldown_and_habit_learning() -> None:
    t0 = datetime(2026, 12, 20, 9, 0, tzinfo=UTC)
    hass = _make_hass(
        [_make_state("weather.home", "cloudy", {"temperature": 2})],
        options={
            CONF_BRIEFING_ENABLED: True,
            CONF_BRIEFING_MODE: "manual",
            CONF_BRIEFING_COOLDOWN_MINUTES: 30,
            CONF_BRIEFING_HABIT_LEARNING: True,
        },
    )
    client = MagicMock()
    client.async_chat_completion = AsyncMock(
        return_value={
            "choices": [
                {
                    "message": {
                        "content": '{"headline":"OK","summary":"Test","priority":"ok"}'
                    }
                }
            ]
        }
    )
    manager = HomeBriefingManager(hass, "entry_1")
    manager._store = MagicMock()
    manager._store.async_load = AsyncMock(return_value={})
    manager._store.async_save = AsyncMock()
    hass.data[DOMAIN]["entry_1"] = {
        DATA_CLIENT: client,
        DATA_BRIEFING_MANAGER: manager,
    }

    # Manual mode records habit open but never triggers LLM
    res = await manager.async_maybe_refresh_on_ui_open(now=t0)
    assert res is None
    assert client.async_chat_completion.await_count == 0
    assert manager.get_habit_summary()["top_hours"] == [f"{t0.weekday()}-09"]

    # Switch to ui_open_cooldown -> triggers once, skips within cooldown, triggers after
    entry = hass.config_entries.async_get_entry("entry_1")
    entry.options[CONF_BRIEFING_MODE] = "ui_open_cooldown"
    res2 = await manager.async_maybe_refresh_on_ui_open(now=t0)
    assert res2 is not None
    assert client.async_chat_completion.await_count == 1

    res3 = await manager.async_maybe_refresh_on_ui_open(now=t0 + timedelta(minutes=10))
    assert res3 is None
    assert client.async_chat_completion.await_count == 1


@pytest.mark.asyncio
async def test_refresh_button_forces_briefing() -> None:
    hass = _make_hass([_make_state("weather.home", "clear", {"temperature": 3})])
    client = MagicMock()
    client.async_chat_completion = AsyncMock(
        return_value={
            "choices": [
                {
                    "message": {
                        "content": '{"headline":"Frisch","summary":"Neu","priority":"info"}'
                    }
                }
            ]
        }
    )
    hass.data[DOMAIN]["entry_1"] = {DATA_CLIENT: client}
    coordinator = MagicMock()
    coordinator.data = {"version": "1.0.3"}
    btn = OmniRouteGenerateBriefingButton(
        coordinator, client, hass.config_entries.async_get_entry("entry_1")
    )
    btn.hass = hass
    await btn.async_press()
    assert client.async_chat_completion.await_count == 1


def _make_entity_registry(entries: dict[str, dict[str, str | None]]) -> SimpleNamespace:
    def _async_get(entity_id: str) -> SimpleNamespace | None:
        meta = entries.get(entity_id)
        if meta is None:
            return None
        return SimpleNamespace(
            hidden_by=meta.get("hidden_by"),
            disabled_by=meta.get("disabled_by"),
        )

    return SimpleNamespace(async_get=_async_get)


def test_collect_home_context_filters_hidden_and_group_members() -> None:
    hass = _make_hass(
        [
            _make_state(
                "light.stehlampe",
                "on",
                {
                    "friendly_name": "Stehlampe",
                    "entity_id": ["light.stehlampe_oben", "light.stehlampe_unten"],
                },
            ),
            _make_state(
                "light.stehlampe_oben", "on", {"friendly_name": "Stehlampe oben"}
            ),
            _make_state(
                "light.stehlampe_unten", "on", {"friendly_name": "Stehlampe unten"}
            ),
            _make_state(
                "light.disabled_lamp", "on", {"friendly_name": "Disabled Lamp"}
            ),
            _make_state("light.bed", "on", {"friendly_name": "Bettlicht"}),
        ]
    )
    hass.data["entity_registry"] = _make_entity_registry(
        {
            "light.stehlampe": {"hidden_by": None, "disabled_by": None},
            "light.stehlampe_oben": {"hidden_by": "user", "disabled_by": None},
            "light.stehlampe_unten": {"hidden_by": "user", "disabled_by": None},
            "light.disabled_lamp": {"hidden_by": None, "disabled_by": "user"},
            "light.bed": {"hidden_by": None, "disabled_by": None},
        }
    )

    ctx = collect_home_context(hass, max_entities=40)
    light_ids = [item["entity_id"] for item in ctx["lights_on"]]
    assert light_ids == ["light.stehlampe", "light.bed"]


def test_parse_briefing_response_dedupes_anomalies_and_strips_redundant_detail() -> (
    None
):
    raw = json.dumps(
        {
            "headline": "Quota alert",
            "summary": "Oracle quota exhausted.",
            "priority": "critical",
            "suggested_actions": [
                {
                    "title": "Stehlampe einschalten",
                    "entity_id": "light.stehlampe",
                    "action": "turn_on",
                    "reason": "Stehlampe einschalten.",
                },
                {
                    "title": "Stehlampe Duplicate",
                    "entity_id": "light.stehlampe",
                    "action": "turn_on",
                    "reason": "Duplicate",
                },
            ],
            "anomalies": [
                {
                    "title": "Oracle VM Quota Exhausted",
                    "entity_id": "binary_sensor.oracle_vm_quota_exhausted",
                    "severity": "critical",
                    "detail": "Oracle VM Quota Exhausted.",
                },
                {
                    "title": "Oracle VM Quota Exhausted Again",
                    "entity_id": "binary_sensor.oracle_vm_quota_exhausted",
                    "severity": "critical",
                    "detail": "Duplicate entry",
                },
            ],
        }
    )
    parsed = parse_briefing_response(raw)
    assert len(parsed["suggested_actions"]) == 1
    assert parsed["suggested_actions"][0]["reason"] == ""
    assert len(parsed["anomalies"]) == 1
    assert parsed["anomalies"][0]["detail"] == ""


@pytest.mark.asyncio
async def test_habit_pg_sync_falls_back_when_postgres_url_unset(monkeypatch) -> None:
    """Ensure habit load/save safely falls back to local .storage when POSTGRES_URL is unset."""
    monkeypatch.delenv("POSTGRES_URL", raising=False)
    hass = _make_hass([])
    manager = HomeBriefingManager(hass, "entry_pg_unset")
    manager._store = MagicMock()
    manager._store.async_load = AsyncMock(
        return_value={"hourly_opens": {"0-08": 1}, "actions": {}}
    )
    manager._store.async_save = AsyncMock()

    await manager.async_record_open(now=datetime(2026, 12, 21, 8, 0, tzinfo=UTC))
    await manager.async_record_action("light.living")
    assert manager._habits["hourly_opens"]["0-08"] == 2
    assert manager._habits["actions"]["light.living"] == 1
    assert manager._store.async_save.await_count == 2


@pytest.mark.asyncio
async def test_habit_pg_sync_loads_merges_and_upserts_when_configured(
    monkeypatch,
) -> None:
    """Ensure habits merge from PostgreSQL and sync back when POSTGRES_URL and asyncpg exist."""
    from custom_components.omniroute import briefing_pg

    monkeypatch.setenv(
        "POSTGRES_URL", "postgresql://user:pass@localhost:5432/omniroute"
    )
    fake_conn = MagicMock()
    fake_conn.execute = AsyncMock()
    fake_conn.fetchrow = AsyncMock(
        return_value={
            "payload": json.dumps(
                {"hourly_opens": {"0-08": 5}, "actions": {"cover.wz": 3}}
            )
        }
    )
    fake_conn.close = AsyncMock()
    fake_asyncpg = MagicMock()
    fake_asyncpg.connect = AsyncMock(return_value=fake_conn)
    monkeypatch.setattr(briefing_pg, "asyncpg", fake_asyncpg)

    hass = _make_hass([])
    manager = HomeBriefingManager(hass, "entry_pg_on")
    manager._store = MagicMock()
    manager._store.async_load = AsyncMock(
        return_value={
            "hourly_opens": {"0-08": 2, "1-09": 1},
            "actions": {"light.bed": 1},
        }
    )
    manager._store.async_save = AsyncMock()

    await manager.async_load()
    assert manager._habits["hourly_opens"] == {"0-08": 5, "1-09": 1}
    assert manager._habits["actions"] == {"light.bed": 1, "cover.wz": 3}
    manager._store.async_save.assert_awaited_once()

    await manager.async_record_action("cover.wz")
    assert manager._habits["actions"]["cover.wz"] == 4
    assert fake_conn.execute.await_count >= 3
    fake_conn.close.assert_awaited()

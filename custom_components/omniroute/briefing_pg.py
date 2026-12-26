"""Optional PostgreSQL habit sync hook for OmniRoute Home Briefing."""

from __future__ import annotations

import json
import logging
import os
import re
from typing import Any

try:
    import asyncpg  # type: ignore[import-not-found]
except ImportError:
    asyncpg = None

try:
    import psycopg2  # type: ignore[import-not-found]
except ImportError:
    psycopg2 = None

from .const import CONF_POSTGRES_URL

_LOGGER = logging.getLogger(__name__)

_PII_ENTITY_RE = re.compile(
    r"(?i)(?:[a-z0-9._%+-]+(?:@|_at_)[a-z0-9._-]+(?:\.|_)(?:com|de|net|org|eu|io)"
    r"|\.tailnet\.|fabiseitz|fmseitz|\b(?:01[567]\d{7,}|49\d{9,})\b"
    r"|de\d{2}\s?\d{4}\s?\d{4}\s?\d{4}\s?\d{4}\s?\d{2})"
)

_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS omniroute_briefing_habits (
    entry_id TEXT PRIMARY KEY,
    payload JSONB NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
)
"""


def get_postgres_url(
    hass: Any | None = None,
    entry_id: str | None = None,
    options: dict[str, Any] | None = None,
) -> str:
    """Resolve PostgreSQL DSN from entry options/data, Infisical cache, or env."""
    if options and str(options.get(CONF_POSTGRES_URL) or "").strip():
        return str(options[CONF_POSTGRES_URL]).strip()

    if hass is not None and entry_id:
        try:
            entry = hass.config_entries.async_get_entry(entry_id)
            if entry is not None:
                for mapping in (getattr(entry, "options", None), getattr(entry, "data", None)):
                    if isinstance(mapping, dict):
                        val = str(mapping.get(CONF_POSTGRES_URL) or "").strip()
                        if val:
                            return val
        except Exception as exc:  # noqa: BLE001
            _LOGGER.debug("Entry option DSN lookup skipped: %s", exc)

    if hass is not None:
        inf_data = getattr(hass, "data", {}).get("infisical")
        if isinstance(inf_data, dict):
            for coord in inf_data.values():
                cache = getattr(coord, "secrets", None) or getattr(coord, "data", None)
                if isinstance(cache, dict):
                    for key in ("POSTGRES_URL", "HERMES_PG_DSN"):
                        val = str(cache.get(key) or "").strip()
                        if val:
                            return val
                elif hasattr(coord, "get_secret"):
                    for key in ("POSTGRES_URL", "HERMES_PG_DSN"):
                        val = str(coord.get_secret(key) or "").strip()
                        if val:
                            return val
        # Also read runtime storage cache written by ha-infisical if present
        cfg = getattr(hass, "config", None)
        if cfg is not None and callable(getattr(cfg, "path", None)):
            try:
                rt_path = cfg.path(".storage/infisical_runtime_secrets.json")
                if rt_path and os.path.isfile(rt_path):
                    with open(rt_path, encoding="utf-8") as fh:
                        raw = json.load(fh)
                    if isinstance(raw, dict):
                        for key in ("POSTGRES_URL", "HERMES_PG_DSN"):
                            val = str(raw.get(key) or "").strip()
                            if val:
                                return val
            except Exception as exc:  # noqa: BLE001
                _LOGGER.debug("Infisical runtime cache DSN lookup skipped: %s", exc)

    for env_key in ("POSTGRES_URL", "HERMES_PG_DSN"):
        val = os.environ.get(env_key, "").strip()
        if val:
            return val
    return ""


def sanitize_habit_actions(
    actions: dict[str, Any] | None,
    *,
    valid_entity_ids: set[str] | None = None,
    rename_map: dict[str, str] | None = None,
) -> dict[str, int]:
    """Drop PII-looking or missing entity IDs and apply optional rename mappings."""
    cleaned: dict[str, int] = {}
    if not isinstance(actions, dict):
        return cleaned
    for raw_eid, raw_cnt in actions.items():
        eid = str(raw_eid or "").strip()
        if not eid:
            continue
        if rename_map and eid in rename_map:
            eid = rename_map[eid]
        if _PII_ENTITY_RE.search(eid):
            continue
        if valid_entity_ids is not None and eid not in valid_entity_ids:
            continue
        try:
            cnt = max(0, int(raw_cnt))
        except (TypeError, ValueError):
            continue
        if cnt > 0:
            cleaned[eid] = max(cleaned.get(eid, 0), cnt)
    return cleaned


def merge_habits(local: dict[str, Any], remote: dict[str, Any]) -> dict[str, Any]:
    """Merge local and remote habit counters by taking max count per key."""
    merged_opens: dict[str, int] = {
        str(k): int(v) for k, v in (local.get("hourly_opens") or {}).items()
    }
    for k, v in (remote.get("hourly_opens") or {}).items():
        key = str(k)
        merged_opens[key] = max(merged_opens.get(key, 0), int(v))

    merged_actions: dict[str, int] = {
        str(k): int(v) for k, v in (local.get("actions") or {}).items()
    }
    for k, v in (remote.get("actions") or {}).items():
        key = str(k)
        merged_actions[key] = max(merged_actions.get(key, 0), int(v))

    return {
        "hourly_opens": merged_opens,
        "actions": sanitize_habit_actions(merged_actions),
    }


def _psycopg2_load(dsn: str, entry_id: str) -> dict[str, Any] | None:
    if psycopg2 is None:
        return None
    conn: Any = None
    try:
        conn = psycopg2.connect(dsn, connect_timeout=3)
        with conn.cursor() as cur:
            cur.execute(_TABLE_SQL)
            cur.execute(
                "SELECT payload FROM omniroute_briefing_habits WHERE entry_id = %s",
                (entry_id,),
            )
            row = cur.fetchone()
        conn.commit()
        if not row:
            return None
        payload = row[0]
        if isinstance(payload, str):
            payload = json.loads(payload)
        return payload if isinstance(payload, dict) else None
    except Exception as exc:  # noqa: BLE001
        _LOGGER.debug("psycopg2 habit load skipped for %s: %s", entry_id, exc)
        return None
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception as exc:  # noqa: BLE001
                _LOGGER.debug("Failed closing psycopg2 load connection: %s", exc)


def _psycopg2_sync(dsn: str, entry_id: str, habits_json: str) -> bool:
    if psycopg2 is None:
        return False
    conn: Any = None
    try:
        conn = psycopg2.connect(dsn, connect_timeout=3)
        with conn.cursor() as cur:
            cur.execute(_TABLE_SQL)
            cur.execute(
                """
                INSERT INTO omniroute_briefing_habits (entry_id, payload, updated_at)
                VALUES (%s, %s::jsonb, NOW())
                ON CONFLICT (entry_id)
                DO UPDATE SET payload = EXCLUDED.payload, updated_at = NOW()
                """,
                (entry_id, habits_json),
            )
        conn.commit()
        return True
    except Exception as exc:  # noqa: BLE001
        _LOGGER.debug("psycopg2 habit sync skipped for %s: %s", entry_id, exc)
        return False
    finally:
        if conn is not None:
            try:
                conn.close()
            except Exception as exc:  # noqa: BLE001
                _LOGGER.debug("Failed closing psycopg2 sync connection: %s", exc)


async def async_load_habits_from_pg(
    entry_id: str,
    *,
    hass: Any | None = None,
    options: dict[str, Any] | None = None,
) -> dict[str, Any] | None:
    """Fetch persisted habits from PostgreSQL via asyncpg or psycopg2 executor fallback."""
    dsn = get_postgres_url(hass=hass, entry_id=entry_id, options=options)
    if not dsn:
        return None
    if asyncpg is None:
        if psycopg2 is None or hass is None or not callable(getattr(hass, "async_add_executor_job", None)):
            return None
        return await hass.async_add_executor_job(_psycopg2_load, dsn, entry_id)

    conn: Any = None
    try:
        conn = await async_pg_connect(dsn)
        await conn.execute(_TABLE_SQL)
        row = await conn.fetchrow(
            "SELECT payload FROM omniroute_briefing_habits WHERE entry_id = $1",
            entry_id,
        )
        if not row:
            return None
        payload = row["payload"]
        if isinstance(payload, str):
            payload = json.loads(payload)
        return payload if isinstance(payload, dict) else None
    except Exception as exc:  # noqa: BLE001
        _LOGGER.debug("PostgreSQL habit load skipped for %s: %s", entry_id, exc)
        return None
    finally:
        if conn is not None:
            try:
                await conn.close()
            except Exception as exc:  # noqa: BLE001
                _LOGGER.debug("Failed closing PostgreSQL habit connection: %s", exc)


async def async_sync_habits_to_pg(
    entry_id: str,
    habits: dict[str, Any],
    *,
    hass: Any | None = None,
    options: dict[str, Any] | None = None,
) -> bool:
    """Upsert sanitized habit counters to PostgreSQL via asyncpg or psycopg2 fallback."""
    dsn = get_postgres_url(hass=hass, entry_id=entry_id, options=options)
    if not dsn:
        return False
    clean_payload = {
        "hourly_opens": dict(habits.get("hourly_opens") or {}),
        "actions": sanitize_habit_actions(habits.get("actions")),
    }
    habits_json = json.dumps(clean_payload, ensure_ascii=False)
    if asyncpg is None:
        if psycopg2 is None or hass is None or not callable(getattr(hass, "async_add_executor_job", None)):
            return False
        return bool(
            await hass.async_add_executor_job(_psycopg2_sync, dsn, entry_id, habits_json)
        )

    conn: Any = None
    try:
        conn = await async_pg_connect(dsn)
        await conn.execute(_TABLE_SQL)
        await conn.execute(
            """
            INSERT INTO omniroute_briefing_habits (entry_id, payload, updated_at)
            VALUES ($1, $2::jsonb, NOW())
            ON CONFLICT (entry_id)
            DO UPDATE SET payload = EXCLUDED.payload, updated_at = NOW()
            """,
            entry_id,
            habits_json,
        )
        return True
    except Exception as exc:  # noqa: BLE001
        _LOGGER.debug("PostgreSQL habit sync skipped for %s: %s", entry_id, exc)
        return False
    finally:
        if conn is not None:
            try:
                await conn.close()
            except Exception as exc:  # noqa: BLE001
                _LOGGER.debug("Failed closing PostgreSQL habit connection: %s", exc)


async def async_pg_connect(dsn: str) -> Any:
    """Open an asyncpg connection with bounded timeout."""
    return await asyncpg.connect(dsn, timeout=3.0)

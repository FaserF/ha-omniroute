"""Optional PostgreSQL habit sync hook for OmniRoute Home Briefing."""

from __future__ import annotations

import json
import logging
import os
from typing import Any

try:
    import asyncpg  # type: ignore[import-not-found]
except ImportError:
    asyncpg = None

_LOGGER = logging.getLogger(__name__)

_TABLE_SQL = """
CREATE TABLE IF NOT EXISTS omniroute_briefing_habits (
    entry_id TEXT PRIMARY KEY,
    payload JSONB NOT NULL,
    updated_at TIMESTAMPTZ NOT NULL DEFAULT NOW()
)
"""


def get_postgres_url() -> str:
    """Return configured PostgreSQL DSN from environment or empty string."""
    return os.environ.get("POSTGRES_URL", "").strip()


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

    return {"hourly_opens": merged_opens, "actions": merged_actions}


async def async_load_habits_from_pg(entry_id: str) -> dict[str, Any] | None:
    """Fetch persisted habits from PostgreSQL when POSTGRES_URL is set."""
    dsn = get_postgres_url()
    if not dsn or asyncpg is None:
        return None
    conn: Any = None
    try:
        conn = await asyncpg.connect(dsn, timeout=3.0)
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


async def async_sync_habits_to_pg(entry_id: str, habits: dict[str, Any]) -> bool:
    """Upsert habit counters to PostgreSQL when POSTGRES_URL is set."""
    dsn = get_postgres_url()
    if not dsn or asyncpg is None:
        return False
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
            json.dumps(habits, ensure_ascii=False),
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

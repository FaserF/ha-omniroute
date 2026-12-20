# Smart Home Briefing & Habit Engine

`ha-omniroute` includes a configurable **Smart Briefing & Context Engine** that turns live Home Assistant state into a structured, low-token briefing directly usable in dashboards (such as Halcyon's `halcyon-welcome-card` and `halcyon-adaptive-card`).

## What It Generates

Each briefing populates `sensor.<entry>_home_briefing` with:

- **State**: concise `headline` (`<= 60` chars)
- **Attributes**:
  - `summary`: 1–2 live-state sentences in your configured language
  - `priority`: `ok`, `info`, `warn`, or `critical`
  - `suggested_actions`: up to 4 contextual actions (`title`, `entity_id`, `action`, `reason`)
  - `anomalies`: up to 4 detected anomalies (`title`, `entity_id`, `severity`, `detail`)
  - `generated_at`, `model`, `language`, `context_hash`, `cached`, `entities_processed_count`, `offline_count`

The sensor inherits from `RestoreEntity`, so the latest briefing survives Home Assistant restarts without making an LLM call on boot.

## Options Flow (All Freely Configurable)

Open **Settings → Devices & Services → OmniRoute → Configure**:

| Option | Default | Description |
| --- | --- | --- |
| `briefing_enabled` | `true` | Master switch for smart briefings |
| `briefing_mode` | `both` | `manual`, `ui_open_cooldown`, `smart_habit`, or `both` |
| `briefing_cooldown_minutes` | `30` | Minimum minutes between automatic UI-open refreshes (`1..1440`) |
| `briefing_model` | `auto/fast` | OmniRoute model or cascade alias |
| `briefing_language` | `auto` | `auto` (HA system language), `de`, `en`, or any custom code |
| `briefing_max_entities` | `40` | Max live entities passed into the context snapshot (`10..120`) |
| `briefing_include_domains` | 10 core domains | Select which domains are analyzed |
| `briefing_custom_focus` | `""` | Optional extra instructions (e.g. transit, energy, chores) |
| `briefing_habit_learning` | `true` | Local-only learning of peak open hours & frequent actions |

## Triggering Refreshes

1. **Manual button**: press `button.<entry>_refresh_home_briefing` (`force=true`).
2. **Service call**: `omniroute.generate_home_briefing` (`model`, `language`, `custom_focus`, `force`, `max_entities`). Supports response data.
3. **HA UI open (cooldown + habit aware)**:
   - Fire event `omniroute_ui_opened` in Home Assistant, **or**
   - Send authenticated `POST /api/omniroute/briefing/touch` from any custom frontend/panel.
   - Automatic refresh only runs when `briefing_enabled` is `true`, mode allows it, and `briefing_cooldown_minutes` has elapsed.

## Privacy & Token Efficiency

- **Context-hash deduplication**: unchanged live states return the cached briefing (`cached: true`) without calling the LLM.
- **No noisy states**: `unavailable`/`unknown` entities are excluded from details and summarized only as `offline_count`.
- **Local habit storage**: weekday/hour open buckets and action counts are stored strictly locally in `.storage/omniroute_briefing_habits_<entry_id>`.
- **Dedicated API key**: Create a dedicated Home Assistant API key in OmniRoute so usage, quotas, and revocation stay isolated per client.

## Halcyon Dashboard Example

```yaml
type: custom:halcyon-welcome-card
name: Fabian
weather: weather.home
message: >
  {% set s = state_attr('sensor.omniroute_gateway_home_briefing', 'summary') %}
  {{ s if s else states('weather.home') }}
```

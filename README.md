<!-- readme:header-start -->
<!-- ha-marketplace:exclude-start -->
<p align="center">
  <img src="https://capsule-render.vercel.app/api?type=waving&color=03a9f4&height=200&section=header&text=OmniRoute&fontSize=44&fontColor=ffffff&fontAlignY=40&desc=Home%20Assistant%20custom%20integration%20for%20OmniRoute%20and%20Hermes%20AI%20%28Conversation%2C%20AI%20Task%2C%20T...&descAlignY=68&descSize=18" alt="OmniRoute Banner" width="100%">
</p>
<!-- ha-marketplace:exclude-end -->

# OmniRoute

<!-- ha-marketplace:exclude-start -->
[![CI](https://github.com/FaserF/ha-omniroute/actions/workflows/ci.yml/badge.svg)](https://github.com/FaserF/ha-omniroute/actions/workflows/ci.yml)
[![Downloads (Current release)](https://img.shields.io/github/downloads/FaserF/ha-omniroute/latest/omniroute.zip?label=Downloads%20(Current%20release)&style=flat-square)](https://github.com/FaserF/ha-omniroute/releases)
[![GitHub Release](https://img.shields.io/github/v/release/FaserF/ha-omniroute?style=flat-square)](https://github.com/FaserF/ha-omniroute/releases)
[![License](https://img.shields.io/github/license/FaserF/ha-omniroute.svg?style=flat-square)](LICENSE)
[![Home Assistant Marketplace (fka HACS)](https://img.shields.io/badge/HA-Marketplace-blue.svg?style=flat-square)](https://my.home-assistant.io/redirect/marketplace_repository/?repository=FaserF/ha-omniroute&category=integration)
[![Add to Home Assistant](https://my.home-assistant.io/badges/config_flow_start.svg)](https://my.home-assistant.io/redirect/config_flow_start/?domain=omniroute)
[![Documentation](https://img.shields.io/badge/docs-Astro_Starlight-blue.svg?style=flat-square)](https://faserf.github.io/ha-omniroute/)
<!-- ha-marketplace:exclude-end -->

Home Assistant custom integration for OmniRoute and Hermes AI (Conversation, AI Task, TTS, STT & Sensors)

## 🧭 Quick Links

| | | | |
| :--- | :--- | :--- | :--- |
| [📖 Docs](https://faserf.github.io/ha-omniroute/) | [✨ Features](#-features) | [📦 Installation](#-installation) | [🐛 Issues](https://github.com/FaserF/ha-omniroute/issues) |
| [🏠 All HA Projects](https://fabiseitz.de/ha) | [🤝 Contributing](#-contributing) | [❤️ Support](#-support-this-project) | [📄 License](#-license) |
<!-- readme:header-end -->

<!-- readme:docs-start -->
## 📖 Website, Live Demo & Documentation

> Explore the website & interactive documentation at **[https://faserf.github.io/ha-omniroute/](https://faserf.github.io/ha-omniroute/)** — featuring full-text search, dark/light mode, configuration guides, and FAQ.

[🛡️ Security](https://faserf.github.io/ha-omniroute/security/) · [📄 Home Briefing](https://faserf.github.io/ha-omniroute/home-briefing/)
<!-- readme:docs-end -->

<!-- readme:auto-start -->

## 🏗️ Architecture Overview

Home Assistant custom integration for OmniRoute and Hermes AI (Conversation, AI Task, TTS, STT & Sensors) (`v1.0.3-dev0`)

- **Type:** `ha-integration`
- **Repository:** `https://github.com/FaserF/ha-omniroute`
- **HA Domain:** `omniroute` (`local_polling`)
- **Detected CLI Flags:** 3 option(s)

## 📋 Prerequisites

- Home Assistant `2026.12.0+`
- HACS / Home Assistant Marketplace (recommended) or manual copy

## 🚀 Quickstart

1. Install via **Home Assistant Marketplace (fka HACS)** or copy `custom_components/omniroute` into your HA `/config/custom_components/`.
2. Restart Home Assistant.
3. Go to **Settings → Devices & Services → Add Integration** and select **OmniRoute**.

## ⚙️ Configuration

| Key | Scope | Type | Description |
| :--- | :--- | :--- | :--- |
| `api_url` | `config:user` | `string/auto` | API URL |
| `api_key` | `config:user` | `string/auto` | API Key (optional) |
| `privacy_accepted` | `config:privacy` | `string/auto` | I understand and accept this data processing |
| `sentinel_issues_opt_in` | `config:privacy` | `string/auto` | Optional: Share redacted error & diagnostic reports via HA Sentinel |
| `sentinel_analytics_opt_in` | `config:privacy` | `string/auto` | Optional: Share anonymous usage counters via HA Sentinel |
| `chat_model` | `options:init` | `option` | Conversation / Assist Model |
| `prompt` | `options:init` | `option` | Assist System Prompt |
| `temperature` | `options:init` | `option` | Assist Temperature |
| `top_p` | `options:init` | `option` | Assist Top P |
| `max_tokens` | `options:init` | `option` | Assist Max Tokens |
| `ai_task_model` | `options:init` | `option` | AI Task Model |
| `ai_task_prompt` | `options:init` | `option` | AI Task System Prompt |
| `ai_task_temperature` | `options:init` | `option` | AI Task Temperature |
| `ai_task_max_tokens` | `options:init` | `option` | AI Task Max Tokens |
| `scan_interval` | `options:init` | `option` | Poll Interval (seconds) |
| `dual_ai_enabled` | `options:init` | `option` | Enable System 1 & 2 Dual-AI Mode |
| `sys1_model` | `options:init` | `option` | System 1 Router Cascade / Model |
| `sys2_model` | `options:init` | `option` | System 2 Responder Cascade / Model |
| `sys1_prompt` | `options:init` | `option` | System 1 Router Prompt |
| `sys2_prompt` | `options:init` | `option` | System 2 Responder Prompt |
| `sys1_temperature` | `options:init` | `option` | System 1 Temperature |
| `sys1_max_tokens` | `options:init` | `option` | System 1 Max Tokens |
| `sys1_timeout` | `options:init` | `option` | System 1 Timeout (seconds) |
| `dual_ai_exposed_only` | `options:init` | `option` | Assist-Exposed Entities Only (Security Filter) |
| `dual_ai_granularity` | `options:init` | `option` | Device Control Granularity |
| `dual_ai_max_choices` | `options:init` | `option` | Max Decision Choices (<= 255) |
| `decisions_api_enabled` | `options:init` | `option` | Auto-Use OpenRouter Decisions API |
| `decisions_api_url` | `options:init` | `option` | Decisions API URL (optional) |
| `decisions_api_key` | `options:init` | `option` | Decisions API Key (optional) |
| `llm_hass_api` | `options:init` | `option` | Reactive AI / MCP Tools (for CHAT turns) |
| `briefing_enabled` | `options:init` | `option` | Enable Smart Home Briefing |
| `briefing_mode` | `options:init` | `option` | Home Briefing Refresh Mode |
| `briefing_cooldown_minutes` | `options:init` | `option` | Briefing Cooldown (minutes) |
| `briefing_model` | `options:init` | `option` | Home Briefing Model / Cascade |
| `briefing_language` | `options:init` | `option` | Home Briefing Language |
| `briefing_max_entities` | `options:init` | `option` | Max Context Entities |
| `briefing_include_domains` | `options:init` | `option` | Domains Included in Briefing Context |
| `briefing_custom_focus` | `options:init` | `option` | Briefing Custom Focus Instructions |
| `briefing_habit_learning` | `options:init` | `option` | Enable Local Habit Learning |

## 🔌 Services & Endpoints

**Home Assistant Services:** `omniroute.analyze_camera`, `omniroute.execute_ai_task`, `omniroute.flush_cache`, `omniroute.generate_embedding`, `omniroute.generate_home_briefing`, `omniroute.generate_image`, `omniroute.refresh_models`, `omniroute.suggest_automations`

## 🔗 Automatic FaserF Ecosystem Connectors

| Connector | Protocol | Integration |
| :--- | :--- | :--- |
| **OmniRoute** | `auto-discovery` | Unified LLM routing upstream |

## 🛠️ Troubleshooting

- `cannot_connect`: Failed to connect to OmniRoute. Verify the `api_url` (including `/v1`), confirm the gateway container/service is reachable from Home Assistant, and check firewall or reverse-proxy rules.
- `invalid_auth`: Invalid authentication credentials. Regenerate or verify your `api_key` in OmniRoute and re-authenticate via **Settings → Devices & Services → OmniRoute → Reconfigure**.
- `invalid_url`: Invalid URL format. Use a full URL such as `http://host:20128/v1` or `https://your-gateway/v1`.
- `no_results`: No matching results found. Please adjust your search.
- `privacy_required`: Please confirm the data processing notice to continue.
- `timeout`: Connection timed out. Confirm network latency/DNS resolution and retry, or increase `sys1_timeout` for slower routing models.
- `unknown`: Unexpected error occurred. Enable debug logging for `custom_components.omniroute` and inspect Home Assistant logs.

<!-- readme:auto-end -->

<!-- readme:install-start -->
<!-- ha-marketplace:exclude-start -->
## 📦 Installation

### Home Assistant Marketplace (fka HACS) (Recommended)

1. Open **Home Assistant Marketplace** (or **HACS**) in Home Assistant.
2. Search for **ha-omniroute** (or add `https://github.com/FaserF/ha-omniroute` as a custom repository).
3. Download the integration and restart Home Assistant.
4. Add the integration via **Settings → Devices & Services → Add Integration** (`omniroute`).

> 💡 **Browse all FaserF Home Assistant integrations & add-ons:** [https://fabiseitz.de/ha](https://fabiseitz.de/ha)

<!-- ha-marketplace:exclude-end -->
<!-- readme:install-end -->

<!-- readme:support-start -->
## ❤️ Support This Project

> I maintain this project in my **free time** — bug hunting, new features, and testing on real hardware. Every donation helps keep open-source projects independent and 100% free.

<div align="center">

[![GitHub Sponsors](https://img.shields.io/badge/Sponsor%20on-GitHub-%23EA4AAA?style=for-the-badge&logo=github-sponsors&logoColor=white)](https://github.com/sponsors/FaserF)&nbsp;&nbsp;
[![PayPal](https://img.shields.io/badge/Donate%20via-PayPal-%2300457C?style=for-the-badge&logo=paypal&logoColor=white)](https://paypal.me/FaserF)

</div>

More sponsorship options: [https://github.com/sponsors/FaserF](https://github.com/sponsors/FaserF)
<!-- readme:support-end -->

<!-- readme:footer-start -->
## 🤖 Autonomous Agent Commands

Interact with `faserf-hermes-agent[bot]` in issues and pull requests:

- `@faserf-hermes-agent review` — Request an on-demand automated code review.
- `@faserf-hermes-agent resolve` — Request autonomous investigation and bugfix PR generation.
- `@faserf-hermes-agent help` — Display supported commands and capabilities.

## 🤝 Contributing

Contributions, issues, and feature requests are welcome via the [issues page](https://github.com/FaserF/ha-omniroute/issues).

## 📄 License

Distributed under the [MIT License](LICENSE).
<!-- readme:footer-end -->

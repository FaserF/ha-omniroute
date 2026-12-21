/* Native zero-dependency Lovelace card for OmniRoute Smart Home Briefing & Context Phase. */
const PHASE_LABELS = {
  commute_alert: { label: "S-Bahn / Pendler-Hinweis", icon: "train", tone: "warn" },
  night: { label: "Nachtmodus", icon: "weather-night", tone: "neutral" },
  evening_dark: { label: "Abend & Dunkel", icon: "moon-waning-crescent", tone: "info" },
  rainy_home: { label: "Regen / Zuhause", icon: "weather-rainy", tone: "info" },
  morning_weekday: { label: "Morgens (Werktag)", icon: "weather-sunset-up", tone: "ok" },
  weekend_relax: { label: "Wochenende", icon: "sofa", tone: "ok" },
  day_bright: { label: "Tag & Hell", icon: "white-balance-sunny", tone: "ok" },
};

const PRIORITY_COLORS = {
  ok: "var(--success-color, #22c55e)",
  info: "var(--info-color, #3b82f6)",
  warn: "var(--warning-color, #f59e0b)",
  critical: "var(--error-color, #ef4444)",
};

function _splitService(action) {
  if (!action) return null;
  if (action.includes(".")) {
    const [domain, service] = action.split(".", 2);
    return { domain, service };
  }
  const map = {
    turn_on: ["homeassistant", "turn_on"],
    turn_off: ["homeassistant", "turn_off"],
    toggle: ["homeassistant", "toggle"],
    open_cover: ["cover", "open_cover"],
    close_cover: ["cover", "close_cover"],
    press: ["button", "press"],
    script: ["script", "turn_on"],
  };
  const pair = map[action];
  return pair ? { domain: pair[0], service: pair[1] } : null;
}

class OmniRouteBriefingCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._config = {};
    this._hass = null;
    this._busy = false;
    this._error = "";
    this._actionFeedback = "";
  }

  setConfig(config) {
    if (!config || !config.entity) {
      throw new Error("Please specify 'entity' (e.g. sensor.omniroute_gateway_home_briefing)");
    }
    this._config = {
      title: "AI Briefing",
      show_phase: true,
      show_actions: true,
      show_anomalies: true,
      ...config,
    };
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    this._render();
  }

  getCardSize() {
    return 4;
  }

  getGridOptions() {
    return { columns: 12, min_columns: 6 };
  }

  async _refreshBriefing() {
    if (!this._hass || this._busy) return;
    this._busy = true;
    this._error = "";
    this._actionFeedback = "";
    this._render();
    try {
      const btn = this._config.button_entity;
      if (btn && this._hass.states[btn]) {
        await this._hass.callService("button", "press", { entity_id: btn });
      } else {
        await this._hass.callService("omniroute", "generate_home_briefing", {
          language: this._config.language || "de",
          force: true,
          ...(this._config.custom_focus ? { custom_focus: this._config.custom_focus } : {}),
        });
      }
      this._actionFeedback = "Aktualisiert";
      setTimeout(() => {
        this._actionFeedback = "";
        this._render();
      }, 2500);
    } catch (err) {
      this._error = err?.message || String(err);
    } finally {
      this._busy = false;
      this._render();
    }
  }

  async _runAction(item) {
    if (!this._hass || !item?.entity_id) return;
    const svc = _splitService(item.action);
    if (!svc) return;
    this._error = "";
    try {
      await this._hass.callService(svc.domain, svc.service, { entity_id: item.entity_id });
      this._actionFeedback = `Ausgeführt: ${item.title || item.entity_id}`;
      setTimeout(() => {
        this._actionFeedback = "";
        this._render();
      }, 2500);
    } catch (err) {
      this._error = err?.message || String(err);
    }
    this._render();
  }

  _esc(val) {
    return String(val ?? "")
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  _normText(val) {
    return String(val ?? "")
      .trim()
      .toLowerCase()
      .replace(/[\s.!?,:;]+$/g, "")
      .trim();
  }

  _render() {
    if (!this.shadowRoot || !this._config.entity) return;
    const stObj = this._hass?.states?.[this._config.entity];
    const phaseObj = this._config.context_phase_entity
      ? this._hass?.states?.[this._config.context_phase_entity]
      : null;

    if (!stObj || stObj.state === "unavailable" || stObj.state === "unknown") {
      this.shadowRoot.innerHTML = "";
      return;
    }

    const attrs = stObj.attributes || {};
    const headline = stObj.state || "Ready";
    const summary = attrs.summary || "";
    const priority = String(attrs.priority || "info").toLowerCase();
    const prioColor = PRIORITY_COLORS[priority] || PRIORITY_COLORS.info;
    const actions = Array.isArray(attrs.suggested_actions) ? attrs.suggested_actions : [];
    const anomalies = Array.isArray(attrs.anomalies) ? attrs.anomalies : [];
    const phaseKey = phaseObj?.state || "";
    const phaseMeta = PHASE_LABELS[phaseKey] || (phaseKey ? { label: phaseKey, icon: "home-analytics", tone: "neutral" } : null);
    const updated = attrs.generated_at
      ? new Date(attrs.generated_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" })
      : "";

    this.shadowRoot.innerHTML = `
      <style>
        ha-card {
          padding: 16px;
          border-radius: var(--ha-card-border-radius, 18px);
          background: var(--ha-card-background, var(--card-background-color, #1e293b));
          color: var(--primary-text-color);
          box-shadow: var(--ha-card-box-shadow, none);
          font-family: var(--paper-font-body1_-_font-family, inherit);
        }
        .header {
          display: flex;
          align-items: center;
          justify-content: space-between;
          gap: 10px;
          margin-bottom: 10px;
        }
        .title-row {
          display: flex;
          align-items: center;
          gap: 8px;
          min-width: 0;
        }
        .dot {
          width: 10px;
          height: 10px;
          border-radius: 50%;
          flex-shrink: 0;
          background: ${prioColor};
        }
        .title {
          font-weight: 600;
          font-size: 1rem;
          white-space: nowrap;
          overflow: hidden;
          text-overflow: ellipsis;
        }
        .badges {
          display: flex;
          align-items: center;
          gap: 6px;
          flex-shrink: 0;
        }
        .pill {
          display: inline-flex;
          align-items: center;
          gap: 4px;
          font-size: 0.72rem;
          padding: 3px 9px;
          border-radius: 999px;
          background: var(--secondary-background-color, rgba(255,255,255,0.08));
          color: var(--secondary-text-color);
        }
        .headline {
          font-size: 1.05rem;
          font-weight: 600;
          margin: 2px 0 6px;
          line-height: 1.3;
        }
        .summary {
          font-size: 0.9rem;
          line-height: 1.45;
          color: var(--secondary-text-color);
          margin: 0 0 12px;
        }
        .section-label {
          font-size: 0.72rem;
          font-weight: 600;
          text-transform: uppercase;
          letter-spacing: 0.04em;
          color: var(--secondary-text-color);
          margin: 10px 0 6px;
        }
        .actions {
          display: grid;
          grid-template-columns: repeat(auto-fit, minmax(140px, 1fr));
          gap: 8px;
          margin-bottom: 10px;
        }
        .action-btn {
          border: 1px solid var(--divider-color, rgba(255,255,255,0.12));
          background: var(--secondary-background-color, rgba(255,255,255,0.06));
          color: var(--primary-text-color);
          border-radius: 12px;
          padding: 9px 11px;
          text-align: left;
          cursor: pointer;
          transition: transform 0.1s ease, background 0.15s ease;
        }
        .action-btn:active { transform: scale(0.98); }
        .action-btn strong { display: block; font-size: 0.85rem; }
        .action-btn span { display: block; font-size: 0.74rem; color: var(--secondary-text-color); margin-top: 2px; }
        .anomaly {
          display: flex;
          flex-direction: column;
          padding: 8px 10px;
          border-radius: 10px;
          margin-bottom: 6px;
          background: rgba(245, 158, 11, 0.14);
          border-left: 3px solid var(--warning-color, #f59e0b);
          font-size: 0.82rem;
        }
        .anomaly.critical {
          background: rgba(239, 68, 68, 0.16);
          border-left-color: var(--error-color, #ef4444);
        }
        .footer {
          display: flex;
          align-items: center;
          justify-content: space-between;
          gap: 8px;
          margin-top: 10px;
        }
        .meta {
          font-size: 0.75rem;
          color: var(--secondary-text-color);
        }
        .refresh {
          display: inline-flex;
          align-items: center;
          gap: 6px;
          border: none;
          border-radius: 999px;
          padding: 8px 14px;
          background: var(--primary-color, #3b82f6);
          color: var(--text-primary-color, #fff);
          font-weight: 600;
          font-size: 0.82rem;
          cursor: pointer;
        }
        .refresh:disabled { opacity: 0.65; cursor: wait; }
        .spin {
          display: inline-block;
          width: 13px;
          height: 13px;
          border: 2px solid currentColor;
          border-right-color: transparent;
          border-radius: 50%;
          animation: sp 0.7s linear infinite;
        }
        @keyframes sp { to { transform: rotate(360deg); } }
        .err {
          margin-top: 8px;
          padding: 8px 10px;
          border-radius: 8px;
          background: rgba(239, 68, 68, 0.15);
          color: var(--error-color, #ef4444);
          font-size: 0.8rem;
        }
      </style>
      <ha-card>
        <div class="header">
          <div class="title-row">
            <span class="dot"></span>
            <span class="title">${this._esc(this._config.title)}</span>
          </div>
          <div class="badges">
            ${this._config.show_phase && phaseMeta ? `<span class="pill">${this._esc(phaseMeta.label)}</span>` : ""}
          </div>
        </div>
        <div class="headline">${this._esc(headline)}</div>
        <p class="summary">${
          summary
            ? this._esc(summary)
            : "Noch kein KI-Briefing generiert. Tippe unten auf „Briefing aktualisieren“."
        }</p>
        ${
          this._config.show_actions && actions.length
            ? `<div class="section-label">Empfohlene Aktionen</div>
               <div class="actions">
                 ${actions
                   .map(
                     (a, i) => `
                   <button class="action-btn" data-idx="${i}">
                     <strong>${this._esc(a.title || a.entity_id)}</strong>
                     ${a.reason && this._normText(a.reason) !== this._normText(a.title || a.entity_id) ? `<span>${this._esc(a.reason)}</span>` : ""}
                   </button>`
                   )
                   .join("")}
               </div>`
            : ""
        }
        ${
          this._config.show_anomalies && anomalies.length
            ? `<div class="section-label">Auffälligkeiten</div>
               ${anomalies
                 .map(
                   (an) => `
                 <div class="anomaly ${an.severity === "critical" ? "critical" : ""}">
                   <strong>${this._esc(an.title)}</strong>
                   ${an.detail && this._normText(an.detail) !== this._normText(an.title) ? `<span>${this._esc(an.detail)}</span>` : ""}
                 </div>`
                 )
                 .join("")}`
            : ""
        }
        <div class="footer">
          <span class="meta">${
            this._actionFeedback
              ? this._esc(this._actionFeedback)
              : updated
                ? `Stand ${this._esc(updated)}`
                : "Bereit"
          }</span>
          <button class="refresh" id="refresh-btn" ${this._busy ? "disabled" : ""}>
            ${this._busy ? `<span class="spin"></span>Aktualisiere…` : `Briefing aktualisieren`}
          </button>
        </div>
        ${this._error ? `<div class="err">${this._esc(this._error)}</div>` : ""}
      </ha-card>
    `;

    const refBtn = this.shadowRoot.getElementById("refresh-btn");
    if (refBtn) {
      refBtn.addEventListener("click", () => this._refreshBriefing());
    }
    this.shadowRoot.querySelectorAll(".action-btn").forEach((el) => {
      el.addEventListener("click", () => {
        const idx = Number(el.getAttribute("data-idx"));
        if (actions[idx]) this._runAction(actions[idx]);
      });
    });
  }
}

if (!customElements.get("omniroute-briefing-card")) {
  customElements.define("omniroute-briefing-card", OmniRouteBriefingCard);
}

window.customCards = window.customCards || [];
if (!window.customCards.some((c) => c.type === "omniroute-briefing-card")) {
  window.customCards.push({
    type: "omniroute-briefing-card",
    name: "OmniRoute AI Briefing Card",
    description: "Live AI Home Briefing, context phase badge, clickable actions, and anomalies.",
  });
}

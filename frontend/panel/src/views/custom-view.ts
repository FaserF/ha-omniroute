import { html, nothing, type TemplateResult } from "lit";
import {
  type AutoOverviewState,
  type HaRepoMeta,
  type OverviewHassApi,
  type TableColumn,
  renderAsyncView,
  renderBarComparison,
  renderBentoKpiCard,
  renderConnectionPulse,
  renderDataTableOrCards,
  renderDonutChartSvg,
  renderHeroCard,
  renderSearchFilterBar,
  renderSegmentedControl,
  renderSparklineSvg,
  renderStatusPill,
} from "@faserf/ha-ui";
import {
  extractOmniRouteSnapshot,
  type OmniRouteEntityRow,
  type OmniRouteSnapshot,
} from "../omniroute-data";

export type GatewaySubTab = "gateway" | "routes" | "entities";

export interface CustomViewState {
  subTab: GatewaySubTab;
  query: string;
  domainFilter: string;
  busyAction: string | null;
}

export interface CustomViewHandlers {
  onSubTabChange: (tab: GatewaySubTab) => void;
  onQueryChange: (query: string) => void;
  onDomainFilterChange: (domain: string) => void;
  onRetry: () => void;
  onRefreshModels: (snap: OmniRouteSnapshot) => void;
  onFlushCache: (snap: OmniRouteSnapshot) => void;
  onGenerateBriefing: (snap: OmniRouteSnapshot) => void;
  onSelectCascade: (snap: OmniRouteSnapshot, option: string) => void;
  onSelectTtsVoice: (snap: OmniRouteSnapshot, option: string) => void;
  onToggleCompression: (snap: OmniRouteSnapshot) => void;
}

function renderGatewayTab(
  snap: OmniRouteSnapshot,
  handlers: CustomViewHandlers,
  busyAction: string | null,
): TemplateResult {
  const healthyProviders = snap.providers.filter((p) => p.healthy).length;
  const degradedProviders = snap.providers.length - healthyProviders;

  return html`
    <div class="or-stack">
      <div class="or-kpi-grid">
        ${renderBentoKpiCard({
          label: "Gateway Latency",
          value: snap.latencyText,
          sub: "Live response time",
          sparkline: snap.latencySeries,
          deltaTone: snap.healthy ? "pos" : "warn",
        })}
        ${renderBentoKpiCard({
          label: "Active Routes",
          value: String(snap.activeCascadesCount),
          sub: snap.activeCascadeCurrent,
          deltaTone: "accent",
        })}
        ${renderBentoKpiCard({
          label: "Daily Tokens",
          value: snap.dailyTokensText,
          sub: `${snap.modelsCount} models available`,
          sparkline: snap.tokenSeries,
        })}
        ${renderBentoKpiCard({
          label: "Estimated Cost",
          value: snap.dailyCostText,
          sub: `Reset: ${snap.quotaReset}`,
          deltaTone: "neutral",
        })}
        ${renderBentoKpiCard({
          label: "Error Rate",
          value: snap.errorRateText,
          sub: `${degradedProviders} degraded`,
          deltaTone: degradedProviders > 0 ? "neg" : "pos",
        })}
      </div>

      <div class="or-two-col">
        <div class="or-card">
          <div class="or-card-head">
            <h3 class="or-card-title">Latency Trend</h3>
            <span class="or-card-sub or-num">${snap.latencyText}</span>
          </div>
          ${renderSparklineSvg(snap.latencySeries, {
            width: 320,
            height: 76,
            color: "var(--faserf-accent)",
            label: "Gateway latency trend",
          }) ?? nothing}
          <div class="or-actions-row">
            <button
              class="or-btn or-btn-primary"
              ?disabled=${busyAction !== null}
              @click=${() => handlers.onRefreshModels(snap)}
            >
              ${busyAction === "refresh" ? "Refreshing…" : "Refresh Models"}
            </button>
            <button
              class="or-btn"
              ?disabled=${busyAction !== null}
              @click=${() => handlers.onFlushCache(snap)}
            >
              ${busyAction === "flush" ? "Flushing…" : "Flush Cache"}
            </button>
            <button
              class="or-btn"
              ?disabled=${busyAction !== null}
              @click=${() => handlers.onGenerateBriefing(snap)}
            >
              ${busyAction === "briefing" ? "Generating…" : "Generate Briefing"}
            </button>
          </div>
        </div>

        <div class="or-card">
          <div class="or-card-head">
            <h3 class="or-card-title">Provider Health Mix</h3>
            ${renderStatusPill(snap.quotaHealth, degradedProviders > 0 ? "warn" : "pos")}
          </div>
          ${renderDonutChartSvg(
            [
              { label: "Healthy", value: Math.max(healthyProviders, 0), color: "var(--faserf-ok)" },
              { label: "Degraded", value: Math.max(degradedProviders, 0), color: "var(--faserf-err)" },
            ],
            {
              size: 164,
              centerLabel: "Providers",
              centerValue: `${healthyProviders}/${snap.providers.length}`,
            },
          )}
        </div>
      </div>

      <div class="or-card">
        <div class="or-card-head">
          <h3 class="or-card-title">Provider Diagnostics</h3>
          <span class="or-card-sub or-num">${healthyProviders} of ${snap.providers.length} healthy</span>
        </div>
        <div class="or-provider-grid">
          ${snap.providers.map(
            (p) => html`
              <div class="or-provider-item">
                <span class="or-provider-name">${p.label}</span>
                ${renderStatusPill(p.status, p.healthy ? "pos" : "neg")}
              </div>
            `,
          )}
        </div>
      </div>
    </div>
  `;
}

function renderRoutesTab(
  snap: OmniRouteSnapshot,
  handlers: CustomViewHandlers,
  busyAction: string | null,
): TemplateResult {
  return html`
    <div class="or-stack">
      <div class="or-card">
        <div class="or-card-head">
          <h3 class="or-card-title">Routing Controls</h3>
          ${renderConnectionPulse(snap.connected, snap.connected ? "Live" : "Offline")}
        </div>
        <div class="or-control-grid">
          <label class="or-field">
            <span class="or-field-label">Active Cascade</span>
            <select
              class="or-select"
              .value=${snap.activeCascadeCurrent}
              ?disabled=${!snap.controlIds.cascadeSelect || busyAction !== null}
              @change=${(e: Event) => {
                const target = e.target as HTMLSelectElement;
                handlers.onSelectCascade(snap, target.value);
              }}
            >
              ${(snap.cascadeOptions.length > 0 ? snap.cascadeOptions : [snap.activeCascadeCurrent]).map(
                (opt) => html`<option value=${opt} ?selected=${opt === snap.activeCascadeCurrent}>${opt}</option>`,
              )}
            </select>
          </label>

          <label class="or-field">
            <span class="or-field-label">TTS Voice</span>
            <select
              class="or-select"
              .value=${snap.ttsVoiceCurrent}
              ?disabled=${!snap.controlIds.ttsSelect || busyAction !== null}
              @change=${(e: Event) => {
                const target = e.target as HTMLSelectElement;
                handlers.onSelectTtsVoice(snap, target.value);
              }}
            >
              ${(snap.ttsVoiceOptions.length > 0 ? snap.ttsVoiceOptions : [snap.ttsVoiceCurrent]).map(
                (opt) => html`<option value=${opt} ?selected=${opt === snap.ttsVoiceCurrent}>${opt}</option>`,
              )}
            </select>
          </label>

          <div class="or-switch-row">
            <div>
              <div class="or-provider-name">Token Compression</div>
              <div class="or-card-sub">${snap.tokenCompressionOn ? "Enabled" : "Disabled"}</div>
            </div>
            <button
              class="or-btn ${snap.tokenCompressionOn ? "or-btn-primary" : ""}"
              aria-pressed=${snap.tokenCompressionOn ? "true" : "false"}
              ?disabled=${!snap.controlIds.compressionSwitch || busyAction !== null}
              @click=${() => handlers.onToggleCompression(snap)}
            >
              ${snap.tokenCompressionOn ? "Turn Off" : "Turn On"}
            </button>
          </div>
        </div>
      </div>

      <div class="or-card">
        <div class="or-card-head">
          <h3 class="or-card-title">Cascade Distribution</h3>
          <span class="or-card-sub or-num">${snap.routes.length} routes</span>
        </div>
        ${renderBarComparison(
          snap.routes.map((r) => ({
            label: r.name,
            value: r.share,
            pct: Math.min(100, r.share),
            displayValue: r.active ? "Active" : "Standby",
            color: r.active ? "var(--faserf-accent)" : "var(--faserf-info)",
          })),
          {
            maxItems: 8,
            emptyHeading: "No routes advertised by gateway",
          },
        )}
      </div>

      ${snap.sampleModels.length > 0
        ? html`
            <div class="or-card">
              <div class="or-card-head">
                <h3 class="or-card-title">Sample Models</h3>
                <span class="or-card-sub or-num">${snap.modelsCount} total</span>
              </div>
              <div class="or-chip-list">
                ${snap.sampleModels.slice(0, 18).map((m) => html`<span class="or-model-chip">${m}</span>`)}
              </div>
            </div>
          `
        : nothing}
    </div>
  `;
}

function renderEntitiesTab(
  snap: OmniRouteSnapshot,
  viewState: CustomViewState,
  handlers: CustomViewHandlers,
): TemplateResult {
  const domains = Array.from(new Set(snap.entities.map((e) => e.domain))).sort();
  const q = viewState.query.trim().toLowerCase();
  const filtered = snap.entities.filter((row) => {
    if (viewState.domainFilter !== "all" && row.domain !== viewState.domainFilter) return false;
    if (!q) return true;
    return (
      row.name.toLowerCase().includes(q) ||
      row.entityId.toLowerCase().includes(q) ||
      row.state.toLowerCase().includes(q)
    );
  });

  const columns: TableColumn<OmniRouteEntityRow>[] = [
    { key: "name", label: "Entity", render: (r) => html`<div><div>${r.name}</div><div class="or-mono">${r.entityId}</div></div>` },
    { key: "domain", label: "Domain", render: (r) => renderStatusPill(r.domain, "neutral") },
    {
      key: "state",
      label: "State",
      render: (r) => renderStatusPill(r.unit ? `${r.state} ${r.unit}` : r.state, r.tone),
    },
    { key: "updated", label: "Updated", render: (r) => html`<span class="or-num">${r.updated}</span>` },
  ];

  return html`
    <div class="or-card">
      ${renderSearchFilterBar({
        query: viewState.query,
        placeholder: "Filter entities by name, id, or state…",
        onQueryChange: handlers.onQueryChange,
        activeChip: viewState.domainFilter,
        onChipChange: handlers.onDomainFilterChange,
        countLabel: `${filtered.length} / ${snap.entities.length}`,
        chips: [
          { id: "all", label: "All", count: snap.entities.length },
          ...domains.map((d) => ({
            id: d,
            label: d,
            count: snap.entities.filter((e) => e.domain === d).length,
          })),
        ],
      })}

      ${renderDataTableOrCards(filtered, columns, (row) => html`
        <div class="or-entity-card">
          <div class="or-entity-row-top">
            <span class="or-provider-name">${row.name}</span>
            ${renderStatusPill(row.unit ? `${row.state} ${row.unit}` : row.state, row.tone)}
          </div>
          <span class="or-mono">${row.entityId}</span>
          <span class="or-card-sub or-num">${row.domain} · ${row.updated}</span>
        </div>
      `)}
    </div>
  `;
}

export function renderCustomView(
  hass: OverviewHassApi | undefined,
  meta: HaRepoMeta,
  overview: AutoOverviewState,
  viewState: CustomViewState,
  handlers: CustomViewHandlers,
): TemplateResult {
  const snapshot = extractOmniRouteSnapshot(hass, overview);

  return html`
    <div class="ha-tab-enter or-stack">
      ${renderHeroCard({
        eyebrow: meta.domain,
        value: "OmniRoute Gateway",
        subtitle: snapshot
          ? `${snapshot.status} · ${snapshot.activeCascadesCount} routes · ${snapshot.modelsCount} models`
          : `${meta.name} routing console`,
        badge: renderStatusPill(
          snapshot ? (snapshot.healthy ? "Healthy" : snapshot.status) : `v${meta.version}`,
          snapshot ? (snapshot.healthy ? "pos" : "warn") : "accent",
        ),
      })}

      ${renderSegmentedControl<GatewaySubTab>(
        [
          { id: "gateway", label: "Gateway" },
          { id: "routes", label: "Routes" },
          { id: "entities", label: "Entities" },
        ],
        viewState.subTab,
        handlers.onSubTabChange,
        "OmniRoute console sections",
      )}

      ${renderAsyncView(
        {
          loading: overview.loading && !snapshot,
          error: overview.error,
          data: snapshot,
          emptyHeading: "No OmniRoute entities found",
          emptyDescription: "Configure an OmniRoute gateway connection in Home Assistant to manage routes and diagnostics.",
        },
        {
          skeletonCount: 4,
          skeletonHeight: "96px",
          skeletonLabel: "Loading OmniRoute gateway telemetry",
          onRetry: handlers.onRetry,
          renderData: (snap) => {
            if (viewState.subTab === "routes") {
              return renderRoutesTab(snap, handlers, viewState.busyAction);
            }
            if (viewState.subTab === "entities") {
              return renderEntitiesTab(snap, viewState, handlers);
            }
            return renderGatewayTab(snap, handlers, viewState.busyAction);
          },
        },
      )}
    </div>
  `;
}

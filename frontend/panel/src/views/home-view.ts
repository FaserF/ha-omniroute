import { html, nothing, type TemplateResult } from "lit";
import {
  type AutoOverviewCallbacks,
  type AutoOverviewState,
  type HaRepoMeta,
  type OverviewHassApi,
  renderAsyncView,
  renderAutoOverview,
  renderBentoKpiCard,
  renderConnectionPulse,
  renderStatusPill,
} from "@faserf/ha-ui";
import { extractOmniRouteSnapshot, type OmniRouteSnapshot } from "../omniroute-data";

export interface OmniRouteActionHandlers {
  busyAction: string | null;
  onRefreshModels: (snap: OmniRouteSnapshot) => void;
  onFlushCache: (snap: OmniRouteSnapshot) => void;
  onGenerateBriefing: (snap: OmniRouteSnapshot) => void;
  onSelectCascade: (snap: OmniRouteSnapshot, option: string) => void;
  onToggleCompression: (snap: OmniRouteSnapshot) => void;
  onOpenGateway: () => void;
}

function renderSummaryHeader(
  snap: OmniRouteSnapshot,
  actions: OmniRouteActionHandlers,
): TemplateResult {
  const tone = snap.healthy ? "pos" : snap.connected ? "warn" : "neg";
  return html`
    <div class="or-stack">
      <div class="or-card">
        <div class="or-card-head">
          <div>
            <h2 class="or-card-title">OmniRoute Gateway Overview</h2>
            <p class="or-card-sub">
              Quota: ${snap.quotaHealth} · Reset: ${snap.quotaReset} · Error rate: ${snap.errorRateText}
            </p>
          </div>
          <div class="or-actions-row">
            ${renderConnectionPulse(snap.connected, snap.connected ? "Online" : "Offline")}
            ${renderStatusPill(snap.healthy ? "Healthy" : snap.status, tone)}
          </div>
        </div>
        <div class="or-actions-row">
          <button
            class="or-btn or-btn-primary"
            ?disabled=${actions.busyAction !== null}
            @click=${() => actions.onRefreshModels(snap)}
          >
            ${actions.busyAction === "refresh" ? "Refreshing…" : "Refresh Models"}
          </button>
          <button
            class="or-btn"
            ?disabled=${actions.busyAction !== null}
            @click=${() => actions.onFlushCache(snap)}
          >
            ${actions.busyAction === "flush" ? "Flushing…" : "Flush Cache"}
          </button>
          <button
            class="or-btn"
            ?disabled=${actions.busyAction !== null}
            @click=${() => actions.onGenerateBriefing(snap)}
          >
            ${actions.busyAction === "briefing" ? "Generating…" : "Run Briefing"}
          </button>
          <button class="or-btn" @click=${() => actions.onOpenGateway()}>
            Open Gateway Console
          </button>
        </div>
      </div>

      <div class="or-kpi-grid">
        ${renderBentoKpiCard({
          label: "Latency",
          value: snap.latencyText,
          sub: "Gateway response",
          sparkline: snap.latencySeries,
          deltaTone: snap.healthy ? "pos" : "warn",
        })}
        ${renderBentoKpiCard({
          label: "Active Cascades",
          value: String(snap.activeCascadesCount),
          sub: snap.activeCascadeCurrent,
          deltaTone: "accent",
        })}
        ${renderBentoKpiCard({
          label: "Models",
          value: String(snap.modelsCount),
          sub: "Available endpoints",
          deltaTone: "accent",
        })}
        ${renderBentoKpiCard({
          label: "Daily Tokens",
          value: snap.dailyTokensText,
          sub: "Today usage",
          sparkline: snap.tokenSeries,
        })}
        ${renderBentoKpiCard({
          label: "Daily Cost",
          value: snap.dailyCostText,
          sub: "Estimated USD",
          deltaTone: "neutral",
        })}
        ${renderBentoKpiCard({
          label: "Error Rate",
          value: snap.errorRateText,
          sub: `${snap.providers.filter((p) => p.healthy).length}/${snap.providers.length} providers OK`,
          deltaTone: snap.errorRatePct > 0 ? "warn" : "pos",
        })}
      </div>

      ${snap.briefing
        ? html`
            <div class="or-card">
              <div class="or-card-head">
                <h3 class="or-card-title">${snap.briefing.headline}</h3>
                ${renderStatusPill(snap.briefing.phase, "accent")}
              </div>
              <p class="or-briefing-text">
                ${snap.briefing.summary || "No briefing summary generated yet."}
              </p>
              <p class="or-card-sub">
                Updated ${snap.briefing.updated} · ${snap.briefing.actionsCount} actions ·
                ${snap.briefing.anomaliesCount} anomalies
              </p>
            </div>
          `
        : nothing}
    </div>
  `;
}

export function renderHomeView(
  hass: OverviewHassApi | undefined,
  meta: HaRepoMeta,
  state: AutoOverviewState,
  callbacks: AutoOverviewCallbacks,
  actions: OmniRouteActionHandlers,
): TemplateResult {
  const snapshot = extractOmniRouteSnapshot(hass, state);
  const beforeDevicesSlot = renderAsyncView(
    {
      loading: state.loading && !snapshot,
      error: state.error,
      data: snapshot,
      emptyHeading: "Waiting for OmniRoute telemetry",
      emptyDescription: "Connect an OmniRoute gateway entry to inspect routes, providers, and usage.",
    },
    {
      skeletonCount: 3,
      skeletonHeight: "88px",
      skeletonLabel: "Loading OmniRoute overview",
      onRetry: callbacks.onReload,
      renderData: (snap) => renderSummaryHeader(snap, actions),
    },
  ) as TemplateResult;

  return renderAutoOverview(hass, meta, state, callbacks, {
    beforeDevicesSlot,
  });
}

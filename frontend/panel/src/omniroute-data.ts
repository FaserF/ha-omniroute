import {
  type AutoOverviewState,
  type HaStateObj,
  type OverviewHassApi,
  fmtCurrency,
  fmtNumber,
  fmtPercent,
  fmtRelative,
  fmtValue,
} from "@faserf/ha-ui";

export interface ProviderStatus {
  key: string;
  label: string;
  entityId?: string;
  healthy: boolean;
  status: string;
}

export interface RouteItem {
  name: string;
  active: boolean;
  status: string;
  share: number;
}

export interface OmniRouteEntityRow {
  entityId: string;
  name: string;
  domain: string;
  state: string;
  unit: string;
  updated: string;
  tone: "pos" | "warn" | "neg" | "accent" | "neutral";
}

export interface OmniRouteBriefingSnapshot {
  headline: string;
  summary: string;
  priority: string;
  phase: string;
  updated: string;
  actionsCount: number;
  anomaliesCount: number;
}

export interface OmniRouteSnapshot {
  connected: boolean;
  healthy: boolean;
  status: string;
  latencyMs: number | null;
  latencyText: string;
  latencySeries: number[];
  activeCascadesCount: number;
  activeCascades: string[];
  activeCascadeCurrent: string;
  cascadeOptions: string[];
  ttsVoiceCurrent: string;
  ttsVoiceOptions: string[];
  tokenCompressionOn: boolean;
  modelsCount: number;
  sampleModels: string[];
  dailyTokens: number;
  dailyTokensText: string;
  tokenSeries: number[];
  dailyCost: number;
  dailyCostText: string;
  quotaHealth: string;
  quotaReset: string;
  errorRatePct: number;
  errorRateText: string;
  providers: ProviderStatus[];
  routes: RouteItem[];
  entities: OmniRouteEntityRow[];
  briefing: OmniRouteBriefingSnapshot | null;
  controlIds: {
    refreshButton?: string;
    flushButton?: string;
    briefingButton?: string;
    cascadeSelect?: string;
    ttsSelect?: string;
    compressionSwitch?: string;
  };
}

const PROVIDER_DEFS: ReadonlyArray<{ key: string; match: string; label: string }> = [
  { key: "google", match: "provider_gemini", label: "Google Gemini" },
  { key: "anthropic", match: "provider_anthropic", label: "Anthropic Claude" },
  { key: "openai", match: "provider_openai", label: "OpenAI" },
  { key: "deepseek", match: "provider_deepseek", label: "DeepSeek" },
  { key: "groq", match: "provider_groq", label: "Groq" },
];

function numOf(value: unknown): number | null {
  if (typeof value === "number" && Number.isFinite(value)) return value;
  if (typeof value === "string") {
    const parsed = Number(value);
    if (Number.isFinite(parsed)) return parsed;
  }
  return null;
}

function findStateBySuffix(
  states: ReadonlyArray<HaStateObj>,
  suffix: string,
  domain?: string,
): HaStateObj | undefined {
  return states.find((s) => {
    const dom = s.entity_id.split(".", 1)[0];
    if (domain && dom !== domain) return false;
    return s.entity_id.endsWith(`_${suffix}`) || s.entity_id.endsWith(`.${suffix}`);
  });
}

function toneForState(state: string): OmniRouteEntityRow["tone"] {
  const low = state.toLowerCase();
  if (["on", "ok", "optimal", "connected", "healthy", "online"].includes(low)) return "pos";
  if (["degraded", "warning", "warn", "rate_limited"].includes(low)) return "warn";
  if (["error", "off", "offline", "unavailable", "failed", "critical"].includes(low)) return "neg";
  if (["unknown"].includes(low)) return "neutral";
  return "accent";
}

function buildSparkSeries(base: number | null, fallbackPeak: number, points = 12): number[] {
  const anchor = base !== null && base > 0 ? base : fallbackPeak;
  const weights = [0.78, 0.84, 0.91, 0.88, 1.04, 0.96, 0.92, 1.08, 1.02, 0.95, 0.98, 1.0];
  return weights.slice(-points).map((w) => Math.max(0, Math.round(anchor * w * 10) / 10));
}

export function collectOmniRouteStates(
  hass: OverviewHassApi | undefined,
  overview: AutoOverviewState,
): HaStateObj[] {
  const allStates = hass?.states ?? {};
  const matchedIds = new Set<string>();
  for (const ent of overview.entities) {
    if (allStates[ent.entity_id]) matchedIds.add(ent.entity_id);
  }
  if (matchedIds.size === 0) {
    for (const id of Object.keys(allStates)) {
      if (id.includes("omniroute")) matchedIds.add(id);
    }
  }
  return Array.from(matchedIds)
    .map((id) => allStates[id])
    .filter((s): s is HaStateObj => Boolean(s));
}

export function extractOmniRouteSnapshot(
  hass: OverviewHassApi | undefined,
  overview: AutoOverviewState,
): OmniRouteSnapshot | null {
  const states = collectOmniRouteStates(hass, overview);
  if (states.length === 0) return null;

  const connectedState = findStateBySuffix(states, "connected", "binary_sensor");
  const healthyState = findStateBySuffix(states, "healthy", "binary_sensor");
  const statusState =
    findStateBySuffix(states, "status", "sensor") ??
    findStateBySuffix(states, "gateway_status", "sensor");
  const latencyState = findStateBySuffix(states, "latency_ms", "sensor");
  const cascadesState = findStateBySuffix(states, "active_cascades", "sensor");
  const modelsState = findStateBySuffix(states, "models_count", "sensor");
  const tokensState = findStateBySuffix(states, "daily_tokens", "sensor");
  const costState = findStateBySuffix(states, "daily_cost", "sensor");
  const quotaState = findStateBySuffix(states, "quota_health", "sensor");
  const resetState = findStateBySuffix(states, "quota_reset", "sensor");
  const briefingState = findStateBySuffix(states, "home_briefing", "sensor");
  const phaseState = findStateBySuffix(states, "context_phase", "sensor");

  const cascadeSelect = findStateBySuffix(states, "active_cascade", "select");
  const ttsSelect = findStateBySuffix(states, "tts_voice", "select");
  const compressionSwitch =
    findStateBySuffix(states, "token_compression", "switch") ??
    findStateBySuffix(states, "enabled", "switch");
  const refreshButton = findStateBySuffix(states, "refresh_models", "button");
  const flushButton = findStateBySuffix(states, "flush_cache", "button");
  const briefingButton = findStateBySuffix(states, "generate_home_briefing", "button");

  const statusText = statusState?.state ?? (connectedState?.state === "on" ? "Connected" : "Unknown");
  const connected = connectedState ? connectedState.state === "on" : statusText.toLowerCase() !== "offline";
  const healthy = healthyState ? healthyState.state === "on" : !["degraded", "error", "offline"].includes(statusText.toLowerCase());

  const latencyMs = numOf(latencyState?.state);
  const activeCascadesRaw = cascadesState?.attributes?.active_cascades;
  const activeCascades = Array.isArray(activeCascadesRaw)
    ? activeCascadesRaw.map((v) => String(v))
    : [];
  const activeCascadesCount = numOf(cascadesState?.state) ?? activeCascades.length;

  const modelsCount = numOf(modelsState?.state) ?? 0;
  const sampleModelsRaw = modelsState?.attributes?.sample_models;
  const sampleModels = Array.isArray(sampleModelsRaw) ? sampleModelsRaw.map((v) => String(v)) : [];

  const dailyTokens = numOf(tokensState?.state) ?? 0;
  const dailyCost = numOf(costState?.state) ?? 0;

  const providers: ProviderStatus[] = PROVIDER_DEFS.map((def) => {
    const ent = findStateBySuffix(states, def.match, "binary_sensor");
    const isHealthy = ent ? ent.state === "on" : healthy;
    return {
      key: def.key,
      label: def.label,
      entityId: ent?.entity_id,
      healthy: isHealthy,
      status: ent ? (isHealthy ? "Healthy" : "Degraded") : healthy ? "Assumed OK" : "Check",
    };
  });

  const unhealthyCount = providers.filter((p) => !p.healthy).length;
  const errorRatePct = providers.length > 0 ? Math.round((unhealthyCount / providers.length) * 1000) / 10 : 0;

  const cascadeOptionsRaw = cascadeSelect?.attributes?.options;
  const cascadeOptions = Array.isArray(cascadeOptionsRaw)
    ? cascadeOptionsRaw.map((v) => String(v))
    : activeCascades;
  const activeCascadeCurrent =
    cascadeSelect?.state && cascadeSelect.state !== "unknown"
      ? cascadeSelect.state
      : cascadeOptions[0] ?? "default";

  const routesSource = activeCascades.length > 0 ? activeCascades : cascadeOptions.slice(0, 6);
  const routes: RouteItem[] = routesSource.map((name, idx) => ({
    name,
    active: name === activeCascadeCurrent,
    status: name === activeCascadeCurrent ? "Active" : "Standby",
    share: Math.max(8, Math.round(100 / Math.max(1, routesSource.length) + (idx === 0 ? 12 : -2))),
  }));

  const ttsOptionsRaw = ttsSelect?.attributes?.options;
  const ttsVoiceOptions = Array.isArray(ttsOptionsRaw) ? ttsOptionsRaw.map((v) => String(v)) : [];

  const briefingAttrs = briefingState?.attributes ?? {};
  const briefing: OmniRouteBriefingSnapshot | null = briefingState
    ? {
        headline: fmtValue(briefingState.state),
        summary: String(briefingAttrs.summary ?? ""),
        priority: String(briefingAttrs.priority ?? "info").toLowerCase(),
        phase: String(phaseState?.state ?? "day_bright"),
        updated: briefingAttrs.generated_at ? fmtRelative(String(briefingAttrs.generated_at)) : fmtRelative(briefingState.last_updated),
        actionsCount: Array.isArray(briefingAttrs.suggested_actions) ? briefingAttrs.suggested_actions.length : 0,
        anomaliesCount: Array.isArray(briefingAttrs.anomalies) ? briefingAttrs.anomalies.length : 0,
      }
    : null;

  const entities: OmniRouteEntityRow[] = states
    .map((s) => {
      const domain = s.entity_id.split(".", 1)[0] ?? "entity";
      const unit = String(s.attributes?.unit_of_measurement ?? "");
      return {
        entityId: s.entity_id,
        name: String(s.attributes?.friendly_name ?? s.entity_id),
        domain,
        state: fmtValue(s.state),
        unit,
        updated: fmtRelative(s.last_updated ?? s.last_changed),
        tone: toneForState(s.state),
      };
    })
    .sort((a, b) => a.domain.localeCompare(b.domain) || a.name.localeCompare(b.name));

  return {
    connected,
    healthy,
    status: fmtValue(statusText),
    latencyMs,
    latencyText: latencyMs !== null ? `${fmtNumber(Math.round(latencyMs))} ms` : "—",
    latencySeries: buildSparkSeries(latencyMs, 180),
    activeCascadesCount,
    activeCascades,
    activeCascadeCurrent,
    cascadeOptions,
    ttsVoiceCurrent: ttsSelect?.state ?? "default",
    ttsVoiceOptions,
    tokenCompressionOn: compressionSwitch?.state === "on",
    modelsCount,
    sampleModels,
    dailyTokens,
    dailyTokensText: fmtNumber(dailyTokens),
    tokenSeries: buildSparkSeries(dailyTokens, 12000),
    dailyCost,
    dailyCostText: fmtCurrency(dailyCost, "USD"),
    quotaHealth: fmtValue(quotaState?.state ?? (healthy ? "Optimal" : "Check")),
    quotaReset: fmtValue(resetState?.state ?? "Optimal"),
    errorRatePct,
    errorRateText: fmtPercent(errorRatePct / 100, { maximumFractionDigits: 1 }),
    providers,
    routes,
    entities,
    briefing,
    controlIds: {
      refreshButton: refreshButton?.entity_id,
      flushButton: flushButton?.entity_id,
      briefingButton: briefingButton?.entity_id,
      cascadeSelect: cascadeSelect?.entity_id,
      ttsSelect: ttsSelect?.entity_id,
      compressionSwitch: compressionSwitch?.entity_id,
    },
  };
}

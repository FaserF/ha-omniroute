import { describe, expect, it } from "vitest";
import { type AutoOverviewState, type OverviewHassApi, resolveInitialPanelRoute } from "@faserf/ha-ui";
import { extractOmniRouteSnapshot } from "./omniroute-data";

function makeOverviewState(entityIds: string[]): AutoOverviewState {
  return {
    loading: false,
    error: "",
    query: "",
    platformFilter: "all",
    expandedEntityIds: {},
    devices: {},
    entities: entityIds.map((id) => ({
      entity_id: id,
      platform: "omniroute",
      device_id: "dev_1",
      config_entry_id: "entry_1",
      disabled_by: null,
    })),
  };
}

describe("ha-omniroute", () => {
  it("resolves initial panel route", () => {
    expect(resolveInitialPanelRoute({ startTab: "overview" }, "")).toEqual({
      tab: "overview",
      sysTab: "config",
    });
  });

  it("returns null snapshot when no omniroute entities exist", () => {
    const snap = extractOmniRouteSnapshot({ states: {} }, makeOverviewState([]));
    expect(snap).toBeNull();
  });

  it("extracts full gateway snapshot with safe formatting", () => {
    const hass: OverviewHassApi = {
      states: {
        "binary_sensor.omniroute_connected": {
          entity_id: "binary_sensor.omniroute_connected",
          state: "on",
          attributes: { friendly_name: "Connected" },
        },
        "binary_sensor.omniroute_healthy": {
          entity_id: "binary_sensor.omniroute_healthy",
          state: "on",
          attributes: { friendly_name: "Healthy" },
        },
        "binary_sensor.omniroute_provider_gemini": {
          entity_id: "binary_sensor.omniroute_provider_gemini",
          state: "on",
          attributes: { friendly_name: "Google Gemini" },
        },
        "binary_sensor.omniroute_provider_groq": {
          entity_id: "binary_sensor.omniroute_provider_groq",
          state: "off",
          attributes: { friendly_name: "Groq" },
        },
        "sensor.omniroute_latency_ms": {
          entity_id: "sensor.omniroute_latency_ms",
          state: "145",
          attributes: { friendly_name: "Latency", unit_of_measurement: "ms" },
        },
        "sensor.omniroute_active_cascades": {
          entity_id: "sensor.omniroute_active_cascades",
          state: "2",
          attributes: { active_cascades: ["auto/smart", "auto/fast"] },
        },
        "sensor.omniroute_models_count": {
          entity_id: "sensor.omniroute_models_count",
          state: "14",
          attributes: { sample_models: ["gemini-2.5-pro", "claude-sonnet"] },
        },
        "sensor.omniroute_daily_tokens": {
          entity_id: "sensor.omniroute_daily_tokens",
          state: "42000",
          attributes: {},
        },
        "sensor.omniroute_daily_cost": {
          entity_id: "sensor.omniroute_daily_cost",
          state: "1.25",
          attributes: { unit_of_measurement: "USD" },
        },
        "select.omniroute_active_cascade": {
          entity_id: "select.omniroute_active_cascade",
          state: "auto/smart",
          attributes: { options: ["auto/smart", "auto/fast"] },
        },
        "switch.omniroute_token_compression": {
          entity_id: "switch.omniroute_token_compression",
          state: "on",
          attributes: {},
        },
      },
    };
    const ids = Object.keys(hass.states ?? {});
    const snap = extractOmniRouteSnapshot(hass, makeOverviewState(ids));
    expect(snap !== null).toBe(true);
    expect(snap?.connected).toBe(true);
    expect(snap?.activeCascadesCount).toBe(2);
    expect(snap?.modelsCount).toBe(14);
    expect(snap?.dailyTokens).toBe(42000);
    expect(snap?.dailyCost).toBe(1.25);
    expect(snap?.tokenCompressionOn).toBe(true);
    expect(snap?.errorRatePct).toBe(20);
    expect(snap?.dailyCostText.includes("NaN")).toBe(false);
    expect(snap?.dailyTokensText.includes("NaN")).toBe(false);
    expect(snap?.latencyText).toBe("145 ms");
    expect(snap?.errorRateText).toBe("20%");
    expect(snap?.entities.length).toBe(ids.length);
  });
});

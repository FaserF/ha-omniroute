import { customElement, state } from "lit/decorators.js";
import repoMeta from "virtual:ha-repo-meta";
import { HaPanelBase, haFintechStyles, type HaRepoMeta } from "@faserf/ha-ui";
import type { OmniRouteSnapshot } from "./omniroute-data";
import { omniroutePanelStyles } from "./styles";
import { renderCustomView, type GatewaySubTab } from "./views/custom-view";
import { renderHomeView } from "./views/home-view";

@customElement("omniroute-panel")
export class HaIntegrationPanel extends HaPanelBase {
  static styles = [...HaPanelBase.baseStyles, haFintechStyles, omniroutePanelStyles];

  @state() private _subTab: GatewaySubTab = "gateway";
  @state() private _entityQuery = "";
  @state() private _domainFilter = "all";
  @state() private _busyAction: string | null = null;

  protected get repoMeta(): HaRepoMeta {
    return repoMeta;
  }

  private async _callHassService(
    actionKey: string,
    domain: string,
    service: string,
    data: Record<string, unknown>,
    successMsg: string,
  ): Promise<void> {
    if (!this.hass?.callService || this._busyAction !== null) return;
    this._busyAction = actionKey;
    try {
      await this.hass.callService(domain, service, data);
      this.showToast(successMsg);
      await this._loadOverview();
    } catch (err) {
      const msg = err instanceof Error ? err.message : String(err);
      this.showToast(`Action failed: ${msg}`);
    } finally {
      this._busyAction = null;
    }
  }

  private _handleRefreshModels(snap: OmniRouteSnapshot): void {
    if (snap.controlIds.refreshButton) {
      void this._callHassService(
        "refresh",
        "button",
        "press",
        { entity_id: snap.controlIds.refreshButton },
        "Models refreshed",
      );
      return;
    }
    void this._callHassService("refresh", "omniroute", "refresh_models", {}, "Models refreshed");
  }

  private _handleFlushCache(snap: OmniRouteSnapshot): void {
    if (snap.controlIds.flushButton) {
      void this._callHassService(
        "flush",
        "button",
        "press",
        { entity_id: snap.controlIds.flushButton },
        "Gateway cache flushed",
      );
      return;
    }
    void this._callHassService("flush", "omniroute", "flush_cache", {}, "Gateway cache flushed");
  }

  private _handleGenerateBriefing(snap: OmniRouteSnapshot): void {
    if (snap.controlIds.briefingButton) {
      void this._callHassService(
        "briefing",
        "button",
        "press",
        { entity_id: snap.controlIds.briefingButton },
        "Home briefing updated",
      );
      return;
    }
    void this._callHassService(
      "briefing",
      "omniroute",
      "generate_home_briefing",
      { force: true },
      "Home briefing updated",
    );
  }

  private _handleSelectCascade(snap: OmniRouteSnapshot, option: string): void {
    if (!snap.controlIds.cascadeSelect) return;
    void this._callHassService(
      "cascade",
      "select",
      "select_option",
      { entity_id: snap.controlIds.cascadeSelect, option },
      `Active cascade set to ${option}`,
    );
  }

  private _handleSelectTtsVoice(snap: OmniRouteSnapshot, option: string): void {
    if (!snap.controlIds.ttsSelect) return;
    void this._callHassService(
      "tts",
      "select",
      "select_option",
      { entity_id: snap.controlIds.ttsSelect, option },
      `TTS voice set to ${option}`,
    );
  }

  private _handleToggleCompression(snap: OmniRouteSnapshot): void {
    if (!snap.controlIds.compressionSwitch) return;
    const nextService = snap.tokenCompressionOn ? "turn_off" : "turn_on";
    void this._callHassService(
      "compression",
      "switch",
      nextService,
      { entity_id: snap.controlIds.compressionSwitch },
      snap.tokenCompressionOn ? "Token compression disabled" : "Token compression enabled",
    );
  }

  protected renderHomeSection() {
    return renderHomeView(this.hass, repoMeta, this._overview, this.getOverviewCallbacks(), {
      busyAction: this._busyAction,
      onRefreshModels: (snap) => this._handleRefreshModels(snap),
      onFlushCache: (snap) => this._handleFlushCache(snap),
      onGenerateBriefing: (snap) => this._handleGenerateBriefing(snap),
      onSelectCascade: (snap, opt) => this._handleSelectCascade(snap, opt),
      onToggleCompression: (snap) => this._handleToggleCompression(snap),
      onOpenGateway: () => {
        this._tab = "custom";
        this._subTab = "gateway";
        this._syncUrl();
      },
    });
  }

  protected renderCustomSection() {
    return renderCustomView(
      this.hass,
      repoMeta,
      this._overview,
      {
        subTab: this._subTab,
        query: this._entityQuery,
        domainFilter: this._domainFilter,
        busyAction: this._busyAction,
      },
      {
        onSubTabChange: (tab) => {
          this._subTab = tab;
        },
        onQueryChange: (q) => {
          this._entityQuery = q;
        },
        onDomainFilterChange: (domain) => {
          this._domainFilter = domain;
        },
        onRetry: () => {
          void this._loadOverview();
        },
        onRefreshModels: (snap) => this._handleRefreshModels(snap),
        onFlushCache: (snap) => this._handleFlushCache(snap),
        onGenerateBriefing: (snap) => this._handleGenerateBriefing(snap),
        onSelectCascade: (snap, opt) => this._handleSelectCascade(snap, opt),
        onSelectTtsVoice: (snap, opt) => this._handleSelectTtsVoice(snap, opt),
        onToggleCompression: (snap) => this._handleToggleCompression(snap),
      },
    );
  }
}

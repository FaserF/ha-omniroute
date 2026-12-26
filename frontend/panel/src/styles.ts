import { css } from "lit";

export const omniroutePanelStyles = css`
  .or-stack {
    display: flex;
    flex-direction: column;
    gap: var(--faserf-space-md, 1rem);
  }

  .or-kpi-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(175px, 1fr));
    gap: var(--faserf-space-sm, 0.75rem);
  }
  @media (min-width: 1024px) {
    .or-kpi-grid {
      grid-template-columns: repeat(5, minmax(0, 1fr));
    }
    .or-kpi-grid.or-kpi-grid-6 {
      grid-template-columns: repeat(3, minmax(0, 1fr));
    }
  }
  @media (min-width: 1360px) {
    .or-kpi-grid.or-kpi-grid-6 {
      grid-template-columns: repeat(6, minmax(0, 1fr));
    }
  }

  .or-two-col {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(290px, 1fr));
    gap: var(--faserf-space-md, 1rem);
  }

  .or-card {
    background: var(--faserf-surface, var(--ha-card-background));
    border: 1px solid var(--faserf-border);
    border-radius: var(--faserf-radius-lg, 16px);
    padding: var(--faserf-space-md, 1rem);
    display: flex;
    flex-direction: column;
    gap: var(--faserf-space-sm, 0.75rem);
  }

  .or-card-head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: var(--faserf-space-xs, 0.5rem);
    flex-wrap: wrap;
  }

  .or-card-title {
    margin: 0;
    font-size: 0.95rem;
    font-weight: 600;
    color: var(--faserf-text);
  }

  .or-card-sub {
    margin: 0;
    font-size: 0.8rem;
    color: var(--faserf-text-muted);
    font-variant-numeric: tabular-nums;
  }

  .or-actions-row {
    display: flex;
    flex-wrap: wrap;
    gap: var(--faserf-space-xs, 0.5rem);
    align-items: center;
  }

  .or-btn {
    display: inline-flex;
    align-items: center;
    justify-content: center;
    gap: 6px;
    border: 1px solid var(--faserf-border-strong, var(--faserf-border));
    background: var(--faserf-surface-2);
    color: var(--faserf-text);
    border-radius: var(--faserf-radius-md, 10px);
    padding: 8px 12px;
    font-size: 0.82rem;
    font-weight: 600;
    font-family: inherit;
    cursor: pointer;
    transition: border-color 0.15s ease, transform 0.1s ease;
  }

  .or-btn:hover:not(:disabled) {
    border-color: var(--faserf-accent);
  }

  .or-btn:active:not(:disabled) {
    transform: scale(0.98);
  }

  .or-btn:disabled {
    opacity: 0.6;
    cursor: wait;
  }

  .or-btn-primary {
    background: var(--faserf-accent);
    color: var(--faserf-on-accent);
    border-color: transparent;
  }

  .or-btn:focus-visible,
  .or-select:focus-visible {
    outline: 2px solid var(--faserf-focus-ring, var(--faserf-accent));
    outline-offset: 2px;
  }

  .or-control-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(210px, 1fr));
    gap: var(--faserf-space-sm, 0.75rem);
  }

  .or-field {
    display: flex;
    flex-direction: column;
    gap: 6px;
  }

  .or-field-label {
    font-size: 0.74rem;
    font-weight: 600;
    text-transform: uppercase;
    letter-spacing: 0.04em;
    color: var(--faserf-text-muted);
  }

  .or-select {
    width: 100%;
    border-radius: var(--faserf-radius-md, 10px);
    border: 1px solid var(--faserf-border-strong, var(--faserf-border));
    background: var(--faserf-surface-2);
    color: var(--faserf-text);
    padding: 8px 10px;
    font-size: 0.85rem;
    font-family: inherit;
  }

  .or-provider-grid {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(150px, 1fr));
    gap: var(--faserf-space-xs, 0.5rem);
  }

  .or-provider-item {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
    padding: 10px 12px;
    border-radius: var(--faserf-radius-md, 10px);
    background: var(--faserf-surface-2);
    border: 1px solid var(--faserf-border);
  }

  .or-provider-name {
    font-size: 0.82rem;
    font-weight: 600;
    color: var(--faserf-text);
  }

  .or-num {
    font-variant-numeric: tabular-nums;
  }

  .or-mono {
    font-family: var(--faserf-font-mono, monospace);
    font-size: 0.78rem;
    color: var(--faserf-text-muted);
  }

  .or-entity-card {
    display: flex;
    flex-direction: column;
    gap: 4px;
    padding: 10px 12px;
    border-radius: var(--faserf-radius-md, 10px);
    background: var(--faserf-surface-2);
    border: 1px solid var(--faserf-border);
  }

  .or-entity-row-top {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 8px;
  }

  .or-chip-list {
    display: flex;
    flex-wrap: wrap;
    gap: 6px;
  }

  .or-model-chip {
    padding: 4px 8px;
    border-radius: 999px;
    background: var(--faserf-surface-2);
    border: 1px solid var(--faserf-border);
    font-family: var(--faserf-font-mono, monospace);
    font-size: 0.74rem;
    color: var(--faserf-text-muted);
  }

  .or-briefing-text {
    margin: 0;
    font-size: 0.86rem;
    line-height: 1.45;
    color: var(--faserf-text-muted);
  }

  .or-switch-row {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: 10px;
    padding: 10px 12px;
    border-radius: var(--faserf-radius-md, 10px);
    background: var(--faserf-surface-2);
    border: 1px solid var(--faserf-border);
  }

  @media (max-width: 640px) {
    .or-kpi-grid,
    .or-kpi-grid.or-kpi-grid-6 {
      grid-template-columns: repeat(2, minmax(0, 1fr));
    }
    .or-actions-row .or-btn {
      flex: 1 1 140px;
    }
  }

  @media (prefers-reduced-motion: reduce) {
    .or-btn {
      transition: none;
    }
    .or-btn:active:not(:disabled) {
      transform: none;
    }
  }
`;

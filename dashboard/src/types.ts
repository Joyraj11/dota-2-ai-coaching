export type DashboardPayload = {
  schema: number;
  view: "normal" | "stale" | "unknown" | "backend_down" | "confirm" | string;
  backend: string;
  health: Record<string, unknown>;
  state: Record<string, unknown>;
  confirm: {
    role: number | null;
    mode: string | null;
    slots: {
      slot: string;
      value: string | null;
      display: string | null;
      unknown: boolean;
      locked?: boolean;
    }[];
    heroes: { name: string; localized_name: string }[];
    own_hero: string | null;
    own_hero_display?: string | null;
    own_side?: string | null;
    own_slot?: string | null;
    draft_from_gsi: boolean;
    note: string;
  };
  timers: {
    clock: number | null;
    clock_text: string;
    paused: boolean;
    running: boolean;
    timers: Array<Record<string, unknown>>;
  };
  patch: { version: string; outdated: boolean };
  overlay_ready: Record<string, unknown>;
};

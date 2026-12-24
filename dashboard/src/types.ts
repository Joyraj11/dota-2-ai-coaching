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
      role?: number | null;
      role_kind?: string | null;
      role_guess?: boolean;
    }[];
    heroes: { name: string; localized_name: string; typical_role?: number }[];
    own_hero: string | null;
    own_hero_display?: string | null;
    own_side?: string | null;
    own_slot?: string | null;
    draft_from_gsi: boolean;
    note: string;
    roles?: Record<string, { role: number; kind: string; guess: boolean }>;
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
  lineup_saved?: boolean;
  setup_needed?: boolean;
  recommendation?: {
    headline?: string;
    strength?: string;
    eta_text?: string;
    why?: Array<{ text: string; fact: string }>;
    against?: Array<{ text: string; fact: string }>;
    alternatives?: Array<{ item: string; choose_if: string }>;
    unknowns?: string[];
    component_next?: string | null;
    outdated_warning?: boolean;
    action?: { type: string; item: string | null };
  };
  enemy_items?: {
    note?: string;
    unknowns?: string[];
    enemies?: Array<{
      slot: string;
      hero: string | null;
      display: string | null;
      buttons: Array<{ item: string; display: string }>;
      entered: Array<{ item: string; display: string; kind: string }>;
    }>;
  };
  blueprint?: Blueprint;
  now?: NowMessage | null;
};

export type NowMessage = {
  id: string;
  headline: string;
  why_now?: string;
  confidence?: string;
  domain?: string;
  evidence?: Array<{ text: string; fact: string }>;
  show_until?: number;
};

export type PlanLine = { plan?: string; name?: string; text?: string; deny?: string };

export type Blueprint = {
  schema?: number;
  version?: number;
  stub?: boolean;
  we_win_by?: PlanLine & { phase_text?: string };
  they_win_by?: PlanLine;
  backup?: PlanLine | null;
  your_job_now?: string;
  power_spike?: string;
  next_item?: string | null;
  team_job?: string | null;
  phase?: string;
  hero_guide?: { phase?: string } | null;
  next_window?: { text?: string; at_game_time?: number | null } | null;
  do_not?: string[];
  would_change_plan?: string[];
  close_call?: boolean;
  confidence?: string;
  changed_because?: { text?: string; game_time?: number | null } | null;
  assumptions?: string[];
  unknown_heroes?: string[];
};

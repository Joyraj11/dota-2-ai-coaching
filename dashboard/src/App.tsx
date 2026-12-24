import { FormEvent, useEffect, useMemo, useRef, useState } from "react";
import type { DashboardPayload } from "./types";

const VIEWS: Record<string, string> = {
  normal: "Live",
  stale: "Feed stale",
  unknown: "Some values unknown",
  backend_down: "Backend down",
  confirm: "Confirm lineup",
};

const ROLE_KEY = "dota-coach-role";
const MODE_KEY = "dota-coach-mode";

function wsUrl(): string {
  const protocol = window.location.protocol === "https:" ? "wss" : "ws";
  const pair = new URLSearchParams(window.location.search).get("pair");
  const suffix = pair ? `?pair=${encodeURIComponent(pair)}` : "";
  return `${protocol}://${window.location.host}/ws${suffix}`;
}

function remembered(key: string, fallback: string): string {
  try {
    return window.localStorage.getItem(key) || fallback;
  } catch {
    return fallback;
  }
}

function remember(key: string, value: string) {
  try {
    window.localStorage.setItem(key, value);
  } catch {
    /* private mode */
  }
}

export function App() {
  const [payload, setPayload] = useState<DashboardPayload | null>(null);
  const [down, setDown] = useState(false);
  const [status, setStatus] = useState("connecting");

  useEffect(() => {
    let closed = false;
    let socket: WebSocket | null = null;
    let retry: number | undefined;

    const connect = () => {
      if (closed) return;
      socket = new WebSocket(wsUrl());
      socket.onopen = () => {
        setDown(false);
        setStatus("connected");
      };
      socket.onmessage = (event) => {
        setPayload(JSON.parse(event.data) as DashboardPayload);
        setDown(false);
      };
      socket.onclose = () => {
        setDown(true);
        setStatus("reconnecting");
        retry = window.setTimeout(connect, 500);
      };
      socket.onerror = () => socket?.close();
    };

    connect();
    const poll = window.setInterval(async () => {
      try {
        const response = await fetch("/api/dashboard");
        if (!response.ok) throw new Error("bad status");
        setPayload((await response.json()) as DashboardPayload);
        setDown(false);
      } catch {
        setDown(true);
      }
    }, 1000);

    return () => {
      closed = true;
      socket?.close();
      window.clearInterval(poll);
      if (retry) window.clearTimeout(retry);
    };
  }, []);

  const view = down ? "backend_down" : payload?.view || "unknown";
  const state = payload?.state || {};
  const items = (state.items_resolved as Array<Record<string, unknown>>) || [];

  return (
    <div className={`page view-${view}`} data-view={view}>
      <header>
        <h1>Dota 2 AI coach</h1>
        <p className="banner" data-testid="view-banner">
          {VIEWS[view] || view} · {status}
        </p>
        <p className="patch">Patch {payload?.patch.version || "unknown"}</p>
      </header>

      {view === "backend_down" && (
        <section className="panel down" data-testid="backend-down">
          <h2>Backend down</h2>
          <p>The coach is not reachable. This page will reconnect on its own.</p>
        </section>
      )}

      {view === "stale" && (
        <section className="panel stale" data-testid="stale">
          <h2>Feed stale</h2>
          <p>Updates stopped. Advice stays off until the next GSI message.</p>
        </section>
      )}

      {payload?.setup_needed && (
        <section className="panel setup" data-testid="setup-needed">
          <h2>Lineup not saved</h2>
          <p>
            Save the lineup, role and mode on the confirm screen. Until then, item
            advice cannot see the enemy heroes and stays weak.
          </p>
        </section>
      )}

      <section className="panel live" data-testid="live-state">
        <h2>Live state</h2>
        <dl>
          <div>
            <dt>Hero</dt>
            <dd data-testid="live-hero">{String(state.hero_display ?? "unknown")}</dd>
          </div>
          <div>
            <dt>Side</dt>
            <dd>{state.team == null ? "unknown" : String(state.team)}</dd>
          </div>
          <div>
            <dt>Clock</dt>
            <dd>{String(state.clock_text ?? "unknown")}</dd>
          </div>
          <div>
            <dt>Gold</dt>
            <dd>{String(state.gold_text ?? "unknown")}</dd>
          </div>
          <div>
            <dt>Level</dt>
            <dd>{state.hero_level == null ? "unknown" : String(state.hero_level)}</dd>
          </div>
          <div>
            <dt>K / D / A</dt>
            <dd>
              {state.kills == null ? "unknown" : String(state.kills)} /{" "}
              {state.deaths == null ? "unknown" : String(state.deaths)} /{" "}
              {state.assists == null ? "unknown" : String(state.assists)}
            </dd>
          </div>
          <div>
            <dt>Last hits</dt>
            <dd>{state.last_hits == null ? "unknown" : String(state.last_hits)}</dd>
          </div>
        </dl>
        <h3>Items</h3>
        {items.length === 0 ? (
          <p>unknown</p>
        ) : (
          <ul>
            {items.map((item) => (
              <li key={String(item.slot)}>
                {String(item.slot_label || item.slot)}: {String(item.display)}
                {item.unknown ? " (unknown)" : ""}
              </li>
            ))}
          </ul>
        )}
        {Array.isArray(state.unknowns) && state.unknowns.length > 0 && (
          <p className="unknowns" data-testid="unknowns">
            Unknown: {(state.unknowns as string[]).join(", ")}
          </p>
        )}
      </section>

      <NowLine payload={payload} />
      <BlueprintPanel payload={payload} />
      <Recommendation payload={payload} />
      <EnemyItems payload={payload} />
      <Timers payload={payload} />
      <Confirm payload={payload} />
    </div>
  );
}

function clock(seconds: number | null | undefined): string {
  if (seconds == null) return "";
  const sign = seconds < 0 ? "-" : "";
  const value = Math.abs(Math.trunc(seconds));
  return `${sign}${Math.floor(value / 60)}:${String(value % 60).padStart(2, "0")}`;
}

function NowLine({ payload }: { payload: DashboardPayload | null }) {
  const now = payload?.now;
  const [rated, setRated] = useState<string | null>(null);
  if (!now) return null;
  async function rate(useful: boolean) {
    if (!now) return;
    await fetch("/api/decision/rate", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ schema: 1, id: now.id, useful }),
    });
    setRated(now.id);
  }
  return (
    <section className="panel now" data-testid="now">
      <h2>Now</h2>
      <p className="headline" data-testid="now-headline">
        {now.headline}
      </p>
      <p>
        {now.why_now} <span className="fact">({now.confidence})</span>
      </p>
      <ul>
        {(now.evidence || []).map((row) => (
          <li key={row.text}>
            {row.text} <span className="fact">({row.fact})</span>
          </li>
        ))}
      </ul>
      {rated === now.id ? (
        <p>Thanks, rated.</p>
      ) : (
        <p>
          <button type="button" data-testid="rate-useful" onClick={() => rate(true)}>
            Useful
          </button>{" "}
          <button type="button" data-testid="rate-not-useful" onClick={() => rate(false)}>
            Not useful
          </button>
        </p>
      )}
    </section>
  );
}

function BlueprintPanel({ payload }: { payload: DashboardPayload | null }) {
  const plan = payload?.blueprint;
  if (!plan) return null;
  if (plan.stub) {
    return (
      <section className="panel blueprint" data-testid="blueprint">
        <h2>Match plan</h2>
        <p data-testid="bp-job">
          My job{plan.hero_guide?.phase ? ` (${plan.hero_guide.phase} game)` : ""}:{" "}
          {plan.your_job_now || "unknown"}
        </p>
        {plan.next_item && <p data-testid="bp-next-item">Next core item: {plan.next_item}</p>}
        {plan.power_spike && <p>Next power spike: {plan.power_spike}</p>}
        <p className="unknowns">Save both lineups on the confirm screen to build the team plan.</p>
      </section>
    );
  }
  const upcoming = plan.next_window;
  const changed = plan.changed_because;
  return (
    <section className="panel blueprint" data-testid="blueprint">
      <h2>Match plan</h2>
      <dl>
        <div>
          <dt>We win by</dt>
          <dd data-testid="bp-ours">
            {plan.we_win_by?.name || "unknown"}
            {plan.close_call ? ` (close call with ${plan.backup?.name ?? "backup"})` : ""}
          </dd>
        </div>
        <div>
          <dt>They win by</dt>
          <dd data-testid="bp-theirs">{plan.they_win_by?.name || "unknown"}</dd>
        </div>
        <div>
          <dt>My job now{plan.hero_guide?.phase ? ` (${plan.hero_guide.phase} game)` : ""}</dt>
          <dd data-testid="bp-job">{plan.your_job_now || "unknown"}</dd>
        </div>
        {plan.team_job && plan.team_job !== plan.your_job_now && (
          <div>
            <dt>In this team plan</dt>
            <dd data-testid="bp-team-job">{plan.team_job}</dd>
          </div>
        )}
        {plan.next_item && (
          <div>
            <dt>Next core item</dt>
            <dd data-testid="bp-next-item">{plan.next_item}</dd>
          </div>
        )}
        <div>
          <dt>Next power spike</dt>
          <dd>{plan.power_spike || "unknown"}</dd>
        </div>
        <div>
          <dt>Next</dt>
          <dd>
            {upcoming?.text || "nothing scheduled"}
            {upcoming?.at_game_time != null ? ` at ${clock(upcoming.at_game_time)}` : ""}
          </dd>
        </div>
        <div>
          <dt>Deny</dt>
          <dd>{plan.they_win_by?.deny || "unknown"}</dd>
        </div>
      </dl>
      {(plan.do_not || []).length > 0 && (
        <ul data-testid="bp-do-not">
          {(plan.do_not || []).map((line) => (
            <li key={line}>{line}</li>
          ))}
        </ul>
      )}
      {(plan.would_change_plan || []).length > 0 && (
        <p>Plan changes if: {(plan.would_change_plan || []).join("; ")}</p>
      )}
      <p data-testid="bp-changed">
        Confidence: {plan.confidence || "unknown"}
        {changed?.text
          ? ` · Last changed at ${clock(changed.game_time)}: ${changed.text}`
          : " · Not changed yet"}
      </p>
      {(plan.assumptions || []).length > 0 && (
        <p className="unknowns">{(plan.assumptions || []).join(" ")}</p>
      )}
    </section>
  );
}

function Recommendation({ payload }: { payload: DashboardPayload | null }) {
  const rec = payload?.recommendation;
  if (!rec) return null;
  return (
    <section className="panel recommendation" data-testid="recommendation">
      <h2>Next item</h2>
      {payload?.patch.outdated && (
        <p className="warning" data-testid="outdated-warning">
          Patch data is outdated. Treat this advice as a warning.
        </p>
      )}
      <p className="headline" data-testid="rec-headline">
        {rec.headline || "No item recommendation yet"}
      </p>
      <p data-testid="rec-strength">
        Strength: {rec.strength || "unknown"}
        {rec.eta_text ? ` · ${rec.eta_text}` : ""}
      </p>
      {rec.component_next && (
        <p>Next component: {rec.component_next.split("_").join(" ")}</p>
      )}
      <ul data-testid="rec-why">
        {(rec.why || []).map((row) => (
          <li key={row.text}>
            {row.text} <span className="fact">({row.fact})</span>
          </li>
        ))}
      </ul>
      {(rec.against || []).length > 0 && (
        <ul data-testid="rec-against">
          {(rec.against || []).map((row) => (
            <li key={row.text}>{row.text}</li>
          ))}
        </ul>
      )}
      {(rec.unknowns || []).length > 0 && (
        <p className="unknowns" data-testid="rec-unknowns">
          Unknown: {(rec.unknowns || []).join("; ")}
        </p>
      )}
    </section>
  );
}

function EnemyItems({ payload }: { payload: DashboardPayload | null }) {
  const panel = payload?.enemy_items;
  if (!panel) return null;
  async function tap(hero: string, item: string) {
    await fetch("/api/match/entry", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ schema: 1, hero, item }),
    });
  }
  async function undo(hero: string, item: string) {
    await fetch("/api/match/entry", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ schema: 1, hero, item, undo: true }),
    });
  }
  return (
    <section className="panel enemy-items" data-testid="enemy-items">
      <h2>Enemy items</h2>
      <p>{panel.note}</p>
      {(panel.unknowns || []).length > 0 && (
        <p className="unknowns" data-testid="enemy-item-unknowns">
          {(panel.unknowns || []).join("; ")}
        </p>
      )}
      {(panel.enemies || []).map((enemy) => (
        <div key={enemy.slot} className="enemy-row" data-testid={`enemy-${enemy.slot}`}>
          <strong>{enemy.display || "unknown"}</strong>
          <div className="item-buttons">
            {enemy.buttons.map((button) => (
              <button
                key={button.item}
                type="button"
                data-testid={`enemy-item-${enemy.slot}-${button.item}`}
                disabled={!enemy.hero}
                onClick={() => enemy.hero && tap(enemy.hero, button.item)}
              >
                {button.display}
              </button>
            ))}
          </div>
          {enemy.entered.length > 0 && (
            <ul>
              {enemy.entered.map((entry) => (
                <li key={`${entry.item}-${entry.display}`}>
                  {entry.display} <span className="fact">(entered)</span>{" "}
                  <button
                    type="button"
                    onClick={() => enemy.hero && undo(enemy.hero, entry.item)}
                  >
                    Undo
                  </button>
                </li>
              ))}
            </ul>
          )}
        </div>
      ))}
    </section>
  );
}

function Timers({ payload }: { payload: DashboardPayload | null }) {
  const timers = payload?.timers;
  return (
    <section className="panel timers" data-testid="timers">
      <h2>Timers {timers?.paused ? "(paused)" : ""}</h2>
      {!timers || timers.timers.length === 0 ? (
        <p>unknown</p>
      ) : (
        <ul>
          {timers.timers.map((timer) => (
            <li key={String(timer.id)}>
              <strong>{String(timer.label)}</strong>{" "}
              {timer.remaining_text
                ? String(timer.remaining_text)
                : String(timer.text || "")}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
}

function Confirm({ payload }: { payload: DashboardPayload | null }) {
  const confirm = payload?.confirm;
  const [role, setRole] = useState(() => remembered(ROLE_KEY, "1"));
  const [mode, setMode] = useState(() => remembered(MODE_KEY, "normal"));
  const [heroes, setHeroes] = useState<Record<string, string>>({});
  const [roles, setRoles] = useState<Record<string, string>>({});
  const [corrected, setCorrected] = useState<Record<string, boolean>>({});
  const [saved, setSaved] = useState("");
  const dirty = useRef(false);

  useEffect(() => {
    if (!confirm) return;
    if (!dirty.current) {
      if (confirm.role) setRole(String(confirm.role));
      if (confirm.mode) setMode(confirm.mode);
      const next: Record<string, string> = {};
      const nextRoles: Record<string, string> = {};
      for (const slot of confirm.slots) {
        if (slot.value) next[slot.slot] = slot.value;
        if (slot.role) nextRoles[slot.slot] = String(slot.role);
      }
      if (confirm.own_slot && confirm.role) {
        nextRoles[confirm.own_slot] = String(confirm.role);
      }
      setHeroes(next);
      setRoles(nextRoles);
    } else {
      if (confirm.own_slot && confirm.own_hero) {
        setHeroes((current) => ({
          ...current,
          [confirm.own_slot as string]: confirm.own_hero as string,
        }));
      }
      if (confirm.own_slot) {
        setRoles((current) => ({ ...current, [confirm.own_slot as string]: role }));
      }
    }
  }, [confirm, role]);

  useEffect(() => {
    if (!confirm || confirm.role) return;
    void fetch("/api/match/setup", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ schema: 1, role: Number(role) }),
    });
  }, [confirm?.role, role]);

  const options = useMemo(() => confirm?.heroes || [], [confirm]);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    if (!mode) {
      setSaved("Choose a mode before saving.");
      return;
    }
    const bodyHeroes = { ...heroes };
    if (confirm?.own_slot && confirm.own_hero) {
      bodyHeroes[confirm.own_slot] = confirm.own_hero;
    }
    const enteredRoles: Record<string, number> = {};
    for (const [slot, value] of Object.entries(roles)) {
      if (corrected[slot]) {
        enteredRoles[slot] = Number(value);
      }
    }
    if (confirm?.own_slot) {
      enteredRoles[confirm.own_slot] = Number(role);
    }
    const response = await fetch("/api/match/setup", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        schema: 1,
        role: Number(role),
        mode,
        heroes: bodyHeroes,
        roles: enteredRoles,
      }),
    });
    if (!response.ok) {
      setSaved("Save failed.");
      return;
    }
    remember(ROLE_KEY, role);
    remember(MODE_KEY, mode);
    dirty.current = false;
    setSaved("Lineup saved.");
  }

  if (!confirm) return null;
  return (
    <section className="panel confirm" data-testid="confirm">
      <h2>Confirm screen</h2>
      <p>{confirm.note}</p>
      <p data-testid="own-hero">
        You: {confirm.own_hero_display || "unknown"}
        {confirm.own_side ? ` on ${confirm.own_side}` : ""}
        {confirm.own_slot ? ` (${confirm.own_slot.replace("_", " ")})` : ""}
      </p>
      <form onSubmit={onSubmit}>
        <label>
          Role
          <select
            data-testid="role"
            value={role}
            onChange={(event) => {
              dirty.current = true;
              setRole(event.target.value);
              if (confirm.own_slot) {
                setCorrected((current) => ({
                  ...current,
                  [confirm.own_slot as string]: true,
                }));
                setRoles((current) => ({
                  ...current,
                  [confirm.own_slot as string]: event.target.value,
                }));
              }
              void fetch("/api/match/setup", {
                method: "POST",
                headers: { "Content-Type": "application/json" },
                body: JSON.stringify({ schema: 1, role: Number(event.target.value) }),
              });
            }}
          >
            {[1, 2, 3, 4, 5].map((value) => (
              <option key={value} value={value}>
                Position {value}
              </option>
            ))}
          </select>
        </label>
        <label>
          Mode
          <select
            data-testid="mode"
            value={mode}
            onChange={(event) => {
              dirty.current = true;
              setMode(event.target.value);
            }}
          >
            <option value="">Choose mode</option>
            <option value="normal">Normal</option>
            <option value="turbo">Turbo</option>
          </select>
        </label>
        <div className="slots">
          {confirm.slots.map((slot) => (
            <HeroField
              key={slot.slot}
              slot={slot.slot}
              value={
                slot.locked && confirm.own_hero
                  ? confirm.own_hero
                  : heroes[slot.slot] || ""
              }
              locked={Boolean(slot.locked)}
              heroes={options}
              role={
                slot.locked
                  ? role
                  : roles[slot.slot] || (slot.role ? String(slot.role) : "")
              }
              roleGuess={
                slot.locked
                  ? false
                  : !corrected[slot.slot] && Boolean(slot.role_guess ?? true)
              }
              roleLocked={Boolean(slot.locked)}
              onChange={(value) => {
                dirty.current = true;
                setHeroes((current) => ({ ...current, [slot.slot]: value }));
                const picked = options.find((hero) => hero.name === value);
                if (picked?.typical_role && !corrected[slot.slot]) {
                  setRoles((current) => ({
                    ...current,
                    [slot.slot]: String(picked.typical_role),
                  }));
                }
              }}
              onRole={(value) => {
                dirty.current = true;
                setCorrected((current) => ({ ...current, [slot.slot]: true }));
                setRoles((current) => ({ ...current, [slot.slot]: value }));
              }}
            />
          ))}
        </div>
        <button type="submit">Save lineup</button>
        {saved && <p data-testid="save-status">{saved}</p>}
      </form>
    </section>
  );
}

function HeroField({
  slot,
  value,
  locked,
  heroes,
  role,
  roleGuess,
  roleLocked,
  onChange,
  onRole,
}: {
  slot: string;
  value: string;
  locked: boolean;
  heroes: { name: string; localized_name: string; typical_role?: number }[];
  role: string;
  roleGuess: boolean;
  roleLocked?: boolean;
  onChange: (value: string) => void;
  onRole: (value: string) => void;
}) {
  const [query, setQuery] = useState("");
  const filtered = heroes.filter((hero) =>
    hero.localized_name.toLowerCase().includes(query.trim().toLowerCase()),
  );
  const selected = heroes.find((hero) => hero.name === value);
  const shown =
    selected && !filtered.some((hero) => hero.name === selected.name)
      ? [selected, ...filtered]
      : filtered;
  return (
    <label>
      {slot.replace("_", " ")}
      {locked ? " (you)" : ""}
      {!locked && (
        <input
          data-testid={`search-${slot}`}
          value={query}
          placeholder="Search hero"
          onChange={(event) => setQuery(event.target.value)}
        />
      )}
      <select
        data-testid={`hero-${slot}`}
        value={value}
        disabled={locked}
        onChange={(event) => onChange(event.target.value)}
      >
        <option value="">unknown</option>
        {shown.map((hero) => (
          <option key={hero.name} value={hero.name}>
            {hero.localized_name}
          </option>
        ))}
      </select>
      <select
        data-testid={`role-${slot}`}
        value={role}
        disabled={Boolean(roleLocked)}
        onChange={(event) => onRole(event.target.value)}
      >
        <option value="">Role unknown</option>
        {[1, 2, 3, 4, 5].map((value) => (
          <option key={value} value={value}>
            Position {value}
            {roleGuess ? " (guess)" : ""}
          </option>
        ))}
      </select>
      {roleLocked && role && (
        <span className="guess" data-testid={`role-own-${slot}`}>
          Your Role choice
        </span>
      )}
      {roleGuess && role && (
        <span className="guess" data-testid={`role-guess-${slot}`}>
          Guessed role, not confirmed
        </span>
      )}
    </label>
  );
}

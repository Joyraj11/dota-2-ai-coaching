import { FormEvent, useEffect, useMemo, useState } from "react";
import type { DashboardPayload } from "./types";

const VIEWS: Record<string, string> = {
  normal: "Live",
  stale: "Feed stale",
  unknown: "Some values unknown",
  backend_down: "Backend down",
  confirm: "Confirm lineup",
};

function wsUrl(): string {
  const protocol = window.location.protocol === "https:" ? "wss" : "ws";
  const pair = new URLSearchParams(window.location.search).get("pair");
  const suffix = pair ? `?pair=${encodeURIComponent(pair)}` : "";
  return `${protocol}://${window.location.host}/ws${suffix}`;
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

      <section className="panel live" data-testid="live-state">
        <h2>Live state</h2>
        <dl>
          <div>
            <dt>Hero</dt>
            <dd>{String(state.hero_display ?? "unknown")}</dd>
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
                {String(item.slot)}: {String(item.display)}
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

      <Timers payload={payload} />
      <Confirm payload={payload} />
    </div>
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
  const [role, setRole] = useState("1");
  const [mode, setMode] = useState("normal");
  const [heroes, setHeroes] = useState<Record<string, string>>({});

  useEffect(() => {
    if (!confirm) return;
    if (confirm.role) setRole(String(confirm.role));
    if (confirm.mode) setMode(confirm.mode);
    const next: Record<string, string> = {};
    for (const slot of confirm.slots) {
      if (slot.value) next[slot.slot] = slot.value;
    }
    setHeroes(next);
  }, [confirm]);

  const options = useMemo(() => confirm?.heroes || [], [confirm]);

  async function onSubmit(event: FormEvent) {
    event.preventDefault();
    await fetch("/api/match/setup", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({
        schema: 1,
        role: Number(role),
        mode,
        heroes,
      }),
    });
  }

  if (!confirm) return null;
  return (
    <section className="panel confirm" data-testid="confirm">
      <h2>Confirm screen</h2>
      <p>{confirm.note}</p>
      <form onSubmit={onSubmit}>
        <label>
          Role
          <select value={role} onChange={(event) => setRole(event.target.value)}>
            {[1, 2, 3, 4, 5].map((value) => (
              <option key={value} value={value}>
                Position {value}
              </option>
            ))}
          </select>
        </label>
        <label>
          Mode
          <select value={mode} onChange={(event) => setMode(event.target.value)}>
            <option value="normal">Normal</option>
            <option value="turbo">Turbo</option>
            <option value="unknown">Unknown</option>
          </select>
        </label>
        <div className="slots">
          {confirm.slots.map((slot) => (
            <label key={slot.slot}>
              {slot.slot.replace("_", " ")}
              <select
                value={heroes[slot.slot] || ""}
                onChange={(event) =>
                  setHeroes((current) => ({ ...current, [slot.slot]: event.target.value }))
                }
              >
                <option value="">unknown</option>
                {options.map((hero) => (
                  <option key={hero.name} value={hero.name}>
                    {hero.localized_name}
                  </option>
                ))}
              </select>
            </label>
          ))}
        </div>
        <button type="submit">Save lineup</button>
      </form>
    </section>
  );
}

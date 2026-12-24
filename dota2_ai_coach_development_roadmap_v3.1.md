# Dota 2 AI Coach — Development Roadmap v3.1

**Version:** 3.1
**Revision date:** 24 December 2026
**Supersedes:** `dota2_ai_coach_development_roadmap_v3.md` (v3.0)
**Baseline:** `main` at `227ed31`, Phases 0–3 merged through PR #9
**Reference documents:** `dota2_ai_coach_development_plan_v2.2.md` (design detail, test method), `dota2_hero_draft_guide_7.42a.md` (draft knowledge), `docs/test-reports/` (progress record)
**Target:** personal Windows desktop application, patch 7.42a
**Primary objective:** a real-time, role-aware Dota 2 coach that recommends what the player should do next and explains why, using only information the player could know.

---

## 1. What changed from v3.0, and why

v3.0's central decision stays: **itemisation is a decision domain inside one Decision Intelligence Engine, not a separate engine.** The changes below fix parts of v3.0 that did not match the code, the data the app can see, or decisions since made.

| # | v3.0 | v3.1 | Reason |
|---|---|---|---|
| 1 | Slice B "Fight or Farm" and Slice C "TP to help" as live decisions | Replaced by **Readiness and power spikes** and **Objectives and defence** slices, built only on observable signals. Fight-or-Farm judgement moves to post-game review | Live state holds the player's own hero only (section 4). Teammate positions, enemy positions and "a fight is happening" are not observable. Those slices would abstain almost every time |
| 2 | PR #12 local model as the item-candidate component | **PR #12 is dropped.** The Phase 3 scoring engine is the item domain. No LLM in any live decision | Player decision, 24 Dec 2026. Also keeps replay deterministic and keeps a 7B model off the gaming GPU, as v2.2 section 9.1 required |
| 3 | "LLM as a bounded component" may rank item candidates | Restores v2.2: **rules decide, the LLM only words finished decisions**, and only outside the live path | Follows from #2 |
| 4 | Blueprint profiles "from patch-aware hero and ability knowledge" with no named source | The player's **draft guide** (`dota2_hero_draft_guide_7.42a.md`) becomes a versioned **draft knowledge pack**, merged with the existing hero threat tags and OpenDota roles | A real source now exists for all 128 heroes: strengths, weaknesses, good with, good against, bad against |
| 5 | Human reviewer gates throughout | The player is the reviewer, and the sign-off says so. Automated consistency and sensitivity checks are added so review is not the only gate | No stronger reviewer is available (P3-B7 is still pending for the same reason) |
| 6 | One recommendation is shown | **One arbitration point and at most one interruption.** The plan, the next item and the timers stay visible as standing panels | Otherwise item advice disappears whenever another candidate ranks higher |
| 7 | Candidates compared on common weighted criteria | **Urgency tiers first, vetoes second, scores only within a tier** | Scores from different domains and horizons are not on the same scale |
| 8 | Attention manager arrives in Phase 6 | A **minimal** attention manager is part of Phase 5 | Phase 5 already hands its output to it |
| 9 | Mistake detectors are a separate system in Phase 6 | Detectors are **corrective candidate sources** that feed the same arbiter | Many v2.2 detectors (unspent gold, buyback, dead with gold, window open) are decisions under another name |
| 10 | MVP only after blueprint, framework and four slices | **MVP = blueprint + item domain + readiness slice**, then 10 games of play | No external reviewer, so the player's own games are the main quality signal and should come sooner |
| 11 | Post-game review after explanations and overlay | Post-game review is Phase 7, explanations Phase 8 | Post-game is where fight and positioning judgement is possible. Phase numbers are renumbered once, here (Appendix A) |

---

## 2. Product vision and principles

During a live match the coach should help answer:

1. How does our team win, and how do they win?
2. What is my role responsible for right now?
3. Am I ready to fight, and when is my next power spike?
4. Which objective comes next, and do I need to defend or prepare?
5. Should I buy an item, finish a component, save gold or keep buyback?
6. Am I repeating a correctable mistake?

After the match it should answer: which decisions cost the most, and what should I focus on next game?

### Principles

- **One decision system.** Items, readiness, objectives and corrections are domains of one engine with one arbitration point.
- **Rules decide, the LLM explains.** No model output chooses, ranks or vetoes a live action. The app is fully useful with every LLM off.
- **Observable only.** A live candidate may only rest on observed, entered or derived facts. Assumed facts may lower or raise confidence, never trigger an urgent message.
- **Unknown stays unknown.** Missing data is never read as zero, false or "no threat".
- **Show your working.** Every recommendation carries its evidence, its fact kinds and the knowledge source behind each claim.
- **Deterministic and replayable.** The same recording always gives the same blueprint history and the same decisions.
- **One thing at a time.** At most one unprompted interruption per minute.
- **Fair-play first.** Unchanged from v2.2 section 3: no memory reading, injection, input automation, hidden enemy information or anti-cheat evasion. Amber features stay off until a written decision.

---

## 3. Current baseline

| Area | State on `main` | Where |
|---|---|---|
| GSI receiver, fair-play filter, recorder, replayer | Done. Phase 0 signed off 23 Dec 2026 | `core/ingest/`, `tools/capture_kit/`, `policy.yaml` |
| State reducer and lifecycle | Done. Pure function, own hero only, entered heroes, roles and enemy items | `core/state/` |
| Patch pack, OpenDota stats, timers | Done. 128 heroes, threat tags, objective timings | `core/knowledge/`, `core/stats/`, `core/timers.py`, `packs/patch/7.42a/` |
| Dashboard and confirm screen | Done | `dashboard/`, `core/dashboard.py`, `core/api/app.py` |
| Item engine | Done. Scoring engine, role packs, 5 hero notes, 41 golden scenarios | `core/items/`, `packs/roles/`, `packs/heroes/`, `tests/scenarios/f_gold.json` |
| Blueprint | Fixed stub inside the item package | `core/items/blueprint_stub.py` |
| Decision engine, attention manager, detectors | Not started | |
| Draft knowledge | Player's guide exists as Markdown, not yet a pack | `dota2_hero_draft_guide_7.42a.md` |

Item advice is published today by `core/dashboard.py`, which calls `recommend()` directly. That call becomes the one place the decision engine replaces.

### Open pull requests

| PR | Content | Decision |
|---|---|---|
| #10 `opendota-hero-item-baseline` | OpenDota item popularity as a hero baseline in the scoring engine | Decide in Sprint 0 on its own merits: run the golden scenarios with and without it |
| #11 `earthshaker-blink-not-orb` | Earthshaker hero notes and veto | Compatible with the scoring engine. Review and merge in Sprint 0 |
| #12 `local-model-item-pick` | Ollama `qwen2.5:7b` picks the item | **Close without merging.** Record the reason in a decision record |

### Outstanding checks (Sprint 0)

1. Phase 1 PC checks: live bot game recorded and replayed to the same final state, spectating turns coaching off, a pause longer than 15 s does not go stale.
2. Phase 2 PC check: a bot game with the dashboard, phone access off.
3. Phase 3 PC check: a bot game with item advice and an entered enemy item.
4. P3-B7: the player rates 50 item recommendations. The sign-off records that the reviewer is the player.

---

## 4. What the live coach can and cannot see

This table decides which decisions are buildable. It comes from `policy.yaml` and the Phase 0 recordings.

| Signal | Source | In `MatchState` today | Usable for live decisions |
|---|---|---|---|
| Clock, day/night, pause, game state | GSI `map` | Yes | Yes |
| Own hero: HP, mana, level, position, alive, respawn, status effects | GSI `hero` | Yes | Yes |
| Own gold, GPM, XPM, last hits, K/D/A | GSI `player` | Yes | Yes |
| Own abilities and items, cooldowns, charges, TP, neutral item | GSI `abilities`, `items` | Yes | Yes |
| Own buyback cost and cooldown | GSI `hero` | Yes | Yes |
| Own buildings' health | GSI `buildings` | Yes | Yes: a falling tower is a defend signal |
| Kill score (both teams) | GSI `map.radiant_score`, `map.dire_score` | **No, add in Sprint 0** | Yes: blueprint revision trigger |
| Roshan killed, Aegis picked up or denied | GSI `events` | Yes, as events | Yes |
| Objective timers (Roshan, Tormentor, runes, neutral tiers) | Patch pack + clock + events | Computed in `core/timers.py` | Yes |
| All ten heroes, roles | Entered on the confirm screen | Yes (roles guessed, labelled) | Yes |
| Enemy items | Entered by tap | Yes | Yes, as entered |
| Allied heroes' HP, position, cooldowns, items | Not sent | No | **No** |
| Enemy positions | Minimap block: Amber, unreliable in Phase 0 | No | **No** (Amber, off) |
| Enemy towers | Not sent | No | No, unless entered |
| "A fight is happening", "the team is grouped" | Not observable | No | **No** |

**Consequence:** live decisions are about the player's own readiness, resources, timings, own buildings and the plan. Decisions that need teammate or enemy positions belong to post-game review, where the replay contains all ten players.

---

## 5. Architecture

Keep the single Python process (FastAPI + asyncio). No new services.

```text
DOTA 2 ──GSI──> Receiver ──> Fair-play filter ──┬──> Recorder
                                                └──> State reducer ──> MatchState
                                                                         │
   Patch pack ─┐                                                         │
   Draft pack ─┼──> Blueprint engine (on triggers) ──> Blueprint ───────┤
   Role packs ─┘                                                         │
                                                                         v
                                                                 Decision context
                                                       (facts with kind + source)
                                                                         │
                          ┌──────────────── DECISION ENGINE ─────────────┴─────┐
                          │ Candidate sources:                                │
                          │   items · readiness · objectives · corrective     │
                          │ Vetoes and hard constraints                       │
                          │ Urgency tiers → rank within tier → abstain?       │
                          │ ONE arbitration point → DecisionResult            │
                          └──────────────────────────┬────────────────────────┘
                                                     │
                     ┌───────────────────────────────┼────────────────────┐
                     v                               v                    v
              Standing panels                  Attention manager    Decision history
          (plan, next item, timers)        (the one interruption)   (beside recording)
                     └──────────────┬────────────────┘
                                    v
                        Dashboard · Voice (Phase 6) · Overlay (Amber)
```

### 5.1 Package layout

| Package | Holds | May import |
|---|---|---|
| `core/draft/` | Draft pack loader and validation | `knowledge` |
| `core/blueprint/` | Team profiles, templates, role translation, revision | `state`, `knowledge`, `draft` |
| `core/decide/` | Contracts, context builder, arbiter, tiers, history | `state`, `knowledge`, `blueprint` (public API only) |
| `core/decide/domains/` | One module per candidate source; `items` wraps `core/items` | `state`, `knowledge`, `core/items` public API |
| `core/attention/` | Interruption policy, cooldowns, repeats | `decide` contracts only |
| `core/items/` | Existing scoring engine, unchanged in role | `state`, `knowledge`, `stats` |

The blueprint stub moves out of `core/items/` when the real blueprint lands. Add an import-boundary test in Sprint 4, because the v2.2 dependency rule is not enforced in CI today.

### 5.2 Arbitration rule

- **One arbitration point.** Only `core/decide` produces recommendations. Domain modules return candidates and never write to the dashboard, the WebSocket or voice. A test enforces this.
- **Standing panels** show the current plan, the best economy candidate (next item or save) and the timers. They update in place and never interrupt.
- **One interruption.** The arbiter's top candidate, if it passes the attention manager, may become the single pushed message ("Now" line, later voice).

### 5.3 Urgency tiers

| Tier | Horizon | Examples | Rule |
|---|---|---|---|
| T0 Survive | Now | Low HP with unused regen, dead with gold and a cheap fix | Always outranks lower tiers if confidence is at least moderate |
| T1 Window | Seconds to about a minute | Own tower losing health and TP ready, Roshan window opening, power spike just reached | Has an expiry time. Dropped, not shown late |
| T2 Strategic | Next few minutes | Blueprint job, prepare for Tormentor, group at the next spike | Changes only on a blueprint revision or a tier-1 event |
| T3 Economy | Next purchase | Buy, finish component, save, keep buyback | Lives in the standing "next item" panel. Interrupts only when it becomes T1 (for example, "this purchase loses buyback") |

Rank only within a tier. Vetoes and hard constraints run before any ranking. A weighted score never overrides a veto.

### 5.4 Real-time path

- `/gsi` keeps doing only: filter, record, reduce. Decisions run on the existing worker thread, newest state wins.
- Blueprint generation runs on triggers, not on every update.
- No network or model call is ever on the decision path.

---

## 6. Phase 4 — Match Blueprint v1

**Purpose:** before detailed advice, know how each team wins, what each role must do, and what would change the plan.

### 6.1 Draft knowledge pack (from the player's guide)

The guide becomes data, not prose read by code at runtime.

1. **Builder:** `tools/draft_pack_builder.py` parses `dota2_hero_draft_guide_7.42a.md` into `packs/draft/7.42a/draft.json`:
   - per hero: `strengths`, `weaknesses` (text), `good_with`, `good_against`, `bad_against` (resolved hero keys, with the bracketed reason kept as text),
   - the "Fast draft checks" table as rules: enemy problem → answer capabilities → example heroes,
   - source file, its hash, patch and date.
2. **Validation** (pack test, runs in CI):
   - every one of the 128 pack heroes has an entry, and no entry is unknown to the patch pack,
   - every named hero resolves to a pack hero key (aliases such as "Underlord", "Nature's Prophet", "Centaur Warrunner" are mapped explicitly),
   - no hero lists itself; no hero is both good with and bad against the same hero,
   - an **asymmetry report** (A is good against B, but B does not list A as bad against): informational, for the player to review, not a failure.
3. **Composition tags.** Free text is not parsed into facts silently. A keyword pass proposes tags into `packs/draft/7.42a/profiles.yaml`; the player reviews and commits them. Tags: `initiation`, `catch`, `save`, `wave_clear`, `push`, `sustain`, `teamfight`, `pickoff`, `split_push`, `global`, `frontline`, `scaling` (early/mid/late), `anti_heal`, `break`, `silence`, `dispel`, `illusions`, `summons`, `burst_magic`, `burst_physical`.
4. **Merge with existing knowledge:** pack `hero_tags` (threat tags with early/mid/late strength) and OpenDota `roles` stay; the draft pack adds composition and matchup knowledge. Where sources disagree, the draft pack wins for composition, the patch pack for threats, and the disagreement is listed in the validation report.
5. **Fact kind:** all draft-pack knowledge is **assumed** knowledge with a named source (`draft_guide@7.42a`). It shapes plans and confidence. It never triggers an urgent message alone.

**Data note.** The guide is the player's own hand-written reference. The coach never fetches from the sites the guide links to (Dota2ProTracker, Dotabuff and similar), whose terms forbid automated use (v2.2 change #1).

**Draft suggestions stay Amber.** The draft pack is used *after* the lineup is entered, for the blueprint. Suggesting picks during the draft needs its own Amber decision.

### 6.2 Team profiles

For each team, from the five entered heroes and their roles:

- **Composition profile:** counts and strengths of each composition tag, weighted by role (a position 5's `save` counts fully; a position 1's `initiation` less).
- **Strength curve:** early / mid / late, from pack threat-tag strengths plus the draft pack `scaling` tag.
- **Synergy pairs:** pairs on the same team that list each other in `good_with`.
- **Matchup map:** our heroes' `good_against` hits on enemies (targets) and `bad_against` hits (threats), per hero.
- **Enemy problems:** which "Fast draft checks" rows the enemy lineup triggers, and whether our team has the answer capability.

Missing heroes give a partial profile, and the blueprint says which heroes are unknown.

### 6.3 Win-condition templates

The eight from v2.2 section 7.1: *deathball push, teamfight combo, pick-off and choke, split push, protect the carry, tempo snowball, Roshan control, outscale and defend.*

Each template is versioned data (`packs/blueprint/templates.yaml`) with:

- required and helpful profile features (with thresholds),
- strength-curve fit (which window it needs),
- actions by game phase and by role,
- power spikes it depends on,
- objective priorities,
- what breaks it, and signs it is failing,
- revision triggers.

Score every template for both teams. Pick a primary and a backup for each. The enemy's plan gives the "what we must deny" line. If the top two are close, say so.

### 6.4 Role translation

For each of positions 1–5, the plan gives a current job, the power spike that matters, what not to do, and the reason, citing the profile feature or matchup behind it. Example: a position 1 Sven in a teamfight-combo plan whose `bad_against` lists the enemy Axe gets "Do not walk in first; arrive after the initiation" with the Axe matchup as evidence.

### 6.5 Live revision

Triggers, all observable:

- own key item completed, or late against the template's expected timing by a set margin,
- kill score swing over a set size within a set time (needs the Sprint 0 state change),
- own tower or barracks lost (own buildings),
- Roshan killed or Aegis taken (events),
- the player dies twice within a few minutes,
- an entered enemy item that the template lists as plan-breaking,
- a template time window opens or closes.

**Stability rule:** the primary plan changes only on a hard trigger, or if the alternative is clearly better at two consecutive soft triggers. Every revision stores old plan, new plan, game time, trigger and evidence.

### 6.6 Blueprint contract

Extend `tests/contracts/blueprint.v1.json` to `blueprint.v2`, based on v2.2 section 7.3: `we_win_by`, `they_win_by` (with `deny`), `your_job_now`, `next_window`, `do_not`, `backup`, `changed_because`, `assumptions`, `unknown_heroes`, plus `evidence` entries that cite profile features, matchups and the draft pack version.

### 6.7 Dashboard

A Match Blueprint panel readable in a few seconds: our win condition, their win condition, my job now, next window or objective, what would change the plan, and why it last changed.

### 6.8 Testing and exit gate

- **40 draft scenarios** (`tests/scenarios/drafts.json`): all eight templates represented as expected answers, all five roles, at least 60 distinct heroes, and partial lineups.
- **Sensitivity tests:** swapping out the hero that defines a plan changes the plan; swapping a hero with the same tags does not.
- **Consistency tests:** the blueprint never names a hero not in the match; every claim cites a profile feature, a matchup or a template; no "do" line contradicts a `bad_against` entry it cites.
- **Replay:** recorded matches give the same blueprint history every run, with a trigger for every change.
- **Review:** the player reviews the 40 drafts and records agreement, disagreements and reasons. Because the draft pack comes from the same player, agreement is partly circular; the sensitivity and consistency tests exist to offset that.

**Exit gate:**

- The player agrees with the primary or backup plan in at least 75% of the 40 drafts, recorded in the sign-off with the reviewer named.
- No plan flips more than once in ten minutes without a hard trigger in recorded games.
- Every pack hero produces a baseline blueprint; unknown heroes degrade without crashing.
- Draft pack validation passes; the asymmetry report has been read.
- The dashboard shows the current plan and its last revision reason.

---

## 7. Phase 5 — Decision Intelligence Engine

**Purpose:** every live recommendation goes through one engine. Items are the first domain.

### 7.1 Decision cycle

1. Take the newest valid state and the current blueprint. If state is stale, paused, spectating or unsupported: abstain.
2. Build the decision context: each fact with value, kind (observed / entered / derived / assumed) and source.
3. Ask each enabled domain for candidates.
4. Apply vetoes and hard constraints. Record each rejection with its reason.
5. Assign each surviving candidate a tier (T0–T3).
6. Rank within tiers. Pick the top candidate of the highest non-empty tier, or abstain if its confidence is below the tier's minimum.
7. Fill the standing panels (plan, best economy candidate, timers).
8. Pass the top candidate to the attention manager, which decides whether it interrupts.
9. Append the cycle to the decision history when the result changed.

### 7.2 Contracts

`candidate.v1`: `id`, `schema`, `domain`, `action` (type and target), `tier`, `horizon` and `expires_at_game_time`, `preconditions`, `benefits`, `costs`, `risks`, `evidence` (text, fact kind, ref), `assumptions`, `confidence` (strong / moderate / close call / low, never a percentage), `uncertainty` reasons.

`recommendation.v2` (extends today's `recommendation.v1`): `id`, `schema`, selected `action`, `headline`, `why_now`, `expected_benefit`, `main_tradeoff`, `evidence`, `confidence`, `reconsider_when`, `alternatives`, `unknowns`, `game_time`, `blueprint_version`, `rules_version`, `patch`.

`DecisionResult`: `now` (one recommendation or an abstention with its reason), `panels`, `rejected` (candidate id + veto reason), `cycle_id`.

### 7.3 Minimal attention manager (moved from Phase 6)

- At most one unprompted interruption per minute (timers the player enabled are excluded).
- No repeat of the same action unless its evidence changed.
- Every interruption expires; expired advice is dropped, not shown late.
- Silent while paused, stale, spectating or dead-and-not-actionable.
- Records shown, suppressed and expired messages with the reason.

The full version (fight detection from own HP changes, quiet modes, focus habit) stays in Phase 6.

### 7.4 Slice A — Item domain

- Wrap `core/items/engine.recommend()` as a candidate source. It returns the top item candidates, "finish component" candidates and the existing keep-buyback option as separate candidates, not one recommendation.
- The engine's vetoes become shared hard constraints: owned, removed this patch, no slot, hero veto, conflict, cannot afford within the horizon.
- New input from the draft pack: **enemy weaknesses as needs.** Where an enemy hero's `weaknesses` or the bracketed `bad_against` reasons name anti-heal, break, silence, true strike and similar, the item domain adds the matching capability need, as assumed evidence with its source.
- Blueprint alignment uses the real blueprint instead of the stub.
- Economy candidates are T3 in the standing panel. They become T1 only for: dead with gold and an affordable component, a purchase that drops below buyback cost after the buyback threshold time, or a key defensive item affordable right before a known objective window.
- `core/dashboard.py` stops calling `recommend()` directly. The item panel reads from `DecisionResult`.
- Keep all 41 existing golden scenarios passing, unchanged.

### 7.5 Slice B — Readiness and power spikes

Candidates, all from own-hero data plus the blueprint:

| Candidate | Evidence | Tier |
|---|---|---|
| "You are at your spike: group / take the objective the plan names" | Key item just completed, or level 6/12/18 reached, with ult and key actives ready | T1, expires after about a minute |
| "Your ult is on cooldown for N s; do not force a fight before it is back" | Ultimate cooldown, blueprint says fights need it | T2 |
| "Your key active (BKB, Blink…) is on cooldown" | Item cooldown | T2 |
| "Low HP and unused regen / go back" | HP %, regen items or charges owned, not fighting by own HP trend | T0 |
| "Spike is N gold away; keep farming before joining" | Gold, income, next item, blueprint spike | T2 |

These never claim that a fight is happening or where enemies are. Wording says what the player has and what the plan needs.

### 7.6 Slice C — Objectives and defence

- **Defend own building:** own tower or barracks health falling over consecutive updates. Candidates: TP to defend, do not TP (TP on cooldown, plan says trade, own spike not ready). Confidence is capped at moderate and the message states that enemy numbers are unknown. Needs tower coordinates in the patch pack to estimate travel distance against TP.
- **Objective preparation:** Roshan window (from events and the pack), Tormentor, neutral tier changes, rune times. Candidate: "prepare for X in N s" when the blueprint's objective priority names it and the player's readiness supports it.
- **Aegis follow-up:** after "Aegis picked up" by our team, the plan's push or fight window opens.

### 7.7 Corrective candidates (seed set)

These v2.2 detectors are candidates in Phase 5 because they are cheap and observable: dead with gold, no TP scroll after laning, unspent gold above the next component for a sustained time, purchase would remove buyback. The rest of the detector catalogue is Phase 6.

### 7.8 Decision history

Per match, `decisions.jsonl` beside the recording: cycle id, game time, state snapshot reference, blueprint version, candidates, rejections with reasons, the result, attention outcome (shown, suppressed, expired) and later the player's rating. Replay rebuilds it identically.

Outcome review must not treat a won fight or game as proof that a decision was right.

### 7.9 Testing and exit gate

- Unit tests for every candidate source, veto and tier assignment.
- Golden scenarios per slice: at least 15 for readiness, 15 for objectives and defence, plus the 41 item scenarios. Each has acceptable and forbidden answers.
- Tier tests: a T0 candidate outranks any T3; an expired T1 is never shown.
- Abstention tests: stale, paused, spectating, missing lineup, missing own hero data.
- Boundary tests: no domain module imports `api` or writes to the WebSocket; only `core/decide` produces recommendations.
- Replay determinism: the same recording gives an identical `decisions.jsonl` on repeated runs.
- Attention tests: never more than one interruption per minute across all recordings.
- Latency: decision cycle under 100 ms at p95 on the player's PC; event to dashboard under 200 ms at p95.

**Exit gate:**

- Items, readiness and objectives run through the same contracts and arbitration.
- Zero hard-constraint violations in golden scenarios.
- Replay is reproducible.
- The player has reviewed at least 50 decisions from recorded games and the disagreement list is in the sign-off.

### 7.10 MVP gate

The MVP is complete when Phase 4 and Slices A and B of Phase 5 pass. Slice C may follow before or after the play period.

At the MVP the app:

- follows and records a live match,
- shows a role-aware blueprint for both teams that revises on observable triggers,
- gives item and save advice through the decision engine,
- tells the player when they are at a power spike and what the plan wants them to do with it,
- interrupts at most once a minute, with evidence and confidence.

Then **play 10 games** with it, rating each interruption useful or not useful (a minimal button is part of the MVP). Use what annoyed or helped to reorder Phase 6 onwards.

---

## 8. Phase 6 — Live Coaching and Voice

**Purpose:** more corrective candidates, deeper role packs, and voice for the few messages that justify it.

- **Detector framework:** each detector is a candidate source with id and version, roles, required signals and their fact kinds, trigger, tier, cooldown, and evidence template. It abstains when a required signal is missing.
- **Detectors**, from v2.2 section 8.2 where observable: CS behind pace (positions 1–3), item timing slipping, ultimate unused for long while the plan says fight, key item idle, wards or smoke held too long (4–5), no save item by timing (4–5), repeated deaths, unspent ability point.
- **Role packs:** deeper position 1 first, baseline for the others. Hero notes refine role defaults.
- **Full attention manager:** fight silence (own HP changing fast, several abilities used), Quiet / Normal / Training modes, two ignored alerts of one kind move it to review.
- **Voice:** Windows built-in speech, templates only, T0 and T1 only.
- **Feedback:** useful / not useful stored against recommendation, detector, domain and blueprint version.

**Exit gate:** at least 80% of 100 reviewed alerts correct; the message limit never exceeded; useful outnumbers not useful at least 3 to 1 over a 10-game period; no alert contradicts the blueprint or the arbiter's current choice; event-to-alert under 200 ms at p95.

---

## 9. Phase 7 — Post-game Review and Habits

**Purpose:** judge what live data cannot: fights, positioning, rotations and teleports. This is where **Fight or Farm** and **TP to help** live.

- Import through OpenDota (parsed, unparsed, private and missing matches handled clearly). Add a local replay parser only if OpenDota is not enough.
- Review deaths, farm gaps, fights (arrival time, abilities unused), teleports, item timings, objective decisions, the blueprint against reality, and which live recommendations were right, wrong or missed.
- Every finding links to a match time and evidence, and separates "wrong given what you could know" from "unlucky".
- **Strict live/replay separation:** replay-only data has its own interfaces and never reaches `core/decide`. A leak test enforces it.
- Habits tracked over comparable games; trends hidden until there are enough. One focus habit at a time, which can raise the priority of related live candidates but never outrank T0 or T1.

**Exit gate:** v2.2 / v3.0 Phase 8 gate unchanged: every finding linked to a time, replay/live comparison within documented tolerances, trends hidden until enough games, export and delete-everything work, post-game works with live mode off.

---

## 10. Phase 8 — Explanations and Optional Overlay

- **Explanations:** an LLM may reword a finished recommendation and its evidence. Every recommendation type has a deterministic template; invalid, slow or unavailable model output falls back to it. No hero, item, number or time outside the evidence. Asynchronous, never on the decision path. **No local model on the gaming GPU during a match**; use an API (match facts only, no Steam ID or names) or run after the game.
- **Overlay:** Amber, off by default. Needs a written decision, Borderless vs Exclusive Fullscreen measured, a separate click-through process without focus, and a frame-rate check.

**Exit gate:** zero unsupported claims in 200 explanations; identical decisions, order and timing with the LLM on and off; overlay failure cannot stop the app.

---

## 11. Later phases (optional)

- **Phase 9 — Screen reading (Amber):** 9a draft portraits, 9b the item bar of an enemy the player selects. Design in `docs/capture-methods-phase-8.md` (rename to phase 9). Gate: at least 98% correct and under 0.5% wrong on 500 crops, frame-rate limit met, a separate Amber decision per capability.
- **Phase 10 — Machine learning:** only with thousands of permitted parsed matches, a named problem the rules answer badly, and a measured baseline. Gradient-boosted trees first, split by match and patch, calibration checked, run silently before any influence. Never bypasses vetoes.
- **Phase 11 — Release quality:** out of scope while personal.

---

## 12. Sprints

Each sprint ends with green tests (`python tools/test.py --through N`), a short sign-off note, and a review before the next starts. Work packages, not calendar commitments.

### Sprint 0 — Stabilise

- Run and record the Phase 1, 2 and 3 PC checks (section 3).
- Close PR #12; add a decision record "No LLM in live decisions" with the reasons from section 1.
- Review and merge PR #11. Run the golden scenarios with and without PR #10; merge it only if it does not lose scenarios, and record the result.
- Add `radiant_score` and `dire_score` to `MatchState` and the reducer, with tests.
- Player rates 50 item recommendations for P3-B7.
- Adopt this roadmap: update `README.md` and sign-off references to the v3.1 phase numbers.

**Deliverable:** a clean, recorded baseline on `main`.

### Sprint 1 — Draft knowledge pack

- `tools/draft_pack_builder.py`, `packs/draft/7.42a/draft.json`, hero alias map.
- Validation tests and the asymmetry report.
- Keyword-proposed `profiles.yaml`; the player reviews and commits it.
- `core/draft/` loader.

**Deliverable:** a validated draft pack for all 128 heroes.

### Sprint 2 — Blueprint engine

- `core/blueprint/`: team profiles, strength curves, synergy and matchup maps, enemy problems.
- Eight templates as data; scoring for both teams; primary and backup.
- Role translation for positions 1–5.
- `blueprint.v2` contract.
- 40 draft scenarios and the sensitivity and consistency tests.

**Deliverable:** blueprints for the 40 drafts, ready for review.

### Sprint 3 — Live blueprint

- Player review of the 40 drafts; adjust templates.
- Revision triggers and the stability rule; blueprint history in the recording folder.
- Dashboard Blueprint panel; the stub leaves `core/items/`.
- Phase 4 sign-off.

**Deliverable:** live, replayable blueprint. **Phase 4 exit gate.**

### Sprint 4 — Decision framework

- `core/decide/`: contracts, context builder, vetoes, tiers, arbiter, abstention, `decisions.jsonl`.
- `core/attention/` minimal version.
- Import-boundary test and the "only `decide` publishes" test.
- Dashboard "Now" line and panels read from `DecisionResult`.

**Deliverable:** a framework that accepts candidates from several domains and publishes one result.

### Sprint 5 — Item domain

- Wrap the scoring engine as a candidate source (section 7.4), including enemy weaknesses from the draft pack.
- Remove the direct `recommend()` call from `core/dashboard.py`.
- All 41 item scenarios pass through the engine.

**Deliverable:** items as a decision domain.

### Sprint 6 — Readiness and power spikes, then MVP

- Slice B candidates and their golden scenarios.
- Seed corrective candidates (section 7.7).
- Useful / not useful button.
- MVP gate; **play 10 games**; reorder the remaining work from the ratings.

**Deliverable:** **MVP.**

### Sprint 7 — Objectives and defence

- Tower coordinates in the patch pack; defend-building and objective-preparation candidates.
- Golden scenarios; Phase 5 sign-off.

**Deliverable:** **Phase 5 exit gate.**

### Sprint 8 onwards

Phase 6 (detectors, full attention manager, voice), then Phase 7 (post-game review), then Phase 8 (explanations), in the order the play period suggests.

---

## 13. Engineering standards

1. The reducer stays a pure function; the clock is passed in.
2. Versioned schemas for state, blueprint, candidates, recommendations and decision results, each with a saved contract example in `tests/contracts/`.
3. Evidence with fact kind and source behind every candidate and recommendation.
4. No network or model call on the decision path.
5. The fair-play filter runs before any data reaches state, recordings or engines.
6. Assumed facts never trigger T0 or T1 alone.
7. Only `core/decide` publishes recommendations.
8. Knowledge is data (patch pack, draft pack, role packs, templates), never constants in code.
9. Standalone, integration and replay regression tests for every phase (v2.2 section 11.5).
10. A written sign-off per phase, naming who reviewed.

### Performance targets

| Measure | Target |
|---|---|
| `/gsi` reply | under 20 ms |
| Decision cycle | under 100 ms at p95 |
| Blueprint regeneration on a trigger | under 500 ms, off the reply path |
| Event to dashboard | under 200 ms at p95 |
| App CPU in a match | under 3% average |
| Frame-rate loss | under 3% |

Targets to measure, not claims. Change them only with recorded measurements.

---

## 14. Risks and controls

| Risk | Control |
|---|---|
| Advice assumes information the player could not have | Section 4 table; observable-only rule; boundary and leak tests |
| Draft guide has errors or is one person's opinion | Labelled as assumed knowledge with source; validation and asymmetry report; sensitivity tests; revisit after each patch |
| Player-as-reviewer bias | Named in sign-offs; automated consistency and sensitivity tests; outcomes reviewed post-game |
| Domains give conflicting advice | One arbitration point; tiers; standing panels vs one interruption |
| Too many messages | Attention manager in Phase 5; one interruption per minute |
| Plan flips | Stability rule; triggers recorded |
| Patch changes break knowledge | Patch pack and draft pack both versioned and validated; patch-day steps from v2.2 section 11.4 |
| Valve policy | Fair-play filter, kill switch, Amber features off, rules re-read before each new live capability. Valve has not approved this app |
| Scope growth | MVP after Sprint 6; everything else reordered by the play period |

---

## 15. Definition of success

The first milestone is not an overlay, voice or a model. It is this:

> At the end of the draft the coach states how each team wins and what the player's role must do. During the game it tells the player, from their own state and the plan, when they are ready, what to buy or save, which objective comes next, and when to defend, through one decision system, with evidence, and without talking too much.

Measures, from v2.2 section 16: after 20 games the player still has it on; the player can state the win condition at the end of the draft without looking; item choices increasingly match the advice before reading it; no live feature uses information the player could not have had.

---

## Appendix A — Phase numbering

| v2.2 | v3.0 | v3.1 |
|---|---|---|
| 0–3 | 0–3 | 0–3 (unchanged) |
| 4 Blueprint | 4 Blueprint | 4 Blueprint (with draft knowledge pack) |
| — | 5 Decision Intelligence Engine | 5 Decision Intelligence Engine (with minimal attention manager) |
| 5 Live mistake coaching | 6 Live Mistake Coaching | 6 Live Coaching and Voice |
| 7 Post-game review | 8 Post-game Review | **7** Post-game Review and Habits |
| 6 Explanations and overlay | 7 Explanations, Voice, Overlay | **8** Explanations and Optional Overlay |
| 8 Screen reading | 9 Screen Reading | 9 Screen Reading |
| 10 Machine learning | 10 Machine Learning | 10 Machine Learning |
| 9 Release quality | 11 Release Quality | 11 Release Quality |

Test folders follow v3.1 numbers: `tests/phases/phase_4/` is the blueprint, `phase_5/` the decision engine.

## Appendix B — Decisions to record

Each becomes a file in `docs/decisions/` when its sprint starts, using the next free number.

1. **Items are a decision domain** (v3.0 Appendix B, kept). Item knowledge stays modular in `core/items/`; only `core/decide` publishes.
2. **No LLM in live decisions** (Sprint 0). PR #12 closed. The LLM may only reword finished decisions, outside the live path, never on the gaming GPU during a match.
3. **Observable-only live decisions** (Sprint 0). Section 4 is the list. Fight-or-Farm and TP-to-help move to post-game review unless a future Amber decision adds a signal.
4. **The draft guide is a knowledge source** (Sprint 1). Parsed into a versioned pack, labelled assumed, validated, reviewed after each patch. Draft-time pick suggestions stay Amber.
5. **Tiers before scores** (Sprint 4). Urgency tiers and vetoes come before ranking; ranking only within a tier.
6. **The player is the reviewer** (Sprint 0). Sign-offs name the reviewer; automated sensitivity and consistency tests support the review.

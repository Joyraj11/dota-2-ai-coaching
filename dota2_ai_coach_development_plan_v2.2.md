# Dota 2 Real-Time AI Coach: Development Plan

**Version:** 2.2 (v2.1 plus a test plan for every phase)
**Date:** 23 December 2026
**Status:** Proposed. Phase 0 must pass before any feature work starts.
**Target:** Windows 10/11, running beside Dota 2
**Game patch at time of writing:** 7.42a
**Roles:** all five positions from the first usable version, with deeper hero knowledge added over time
**Stack:** Python core, browser dashboard (React + TypeScript), optional overlay shell later

---

## 0. What changed from v1.0, and why

v1.0 had sound principles: rules decide and the LLM explains, unknown stays unknown, everything is testable from fixtures. Those are kept. The changes below fix assumptions that did not survive checking, and bring your actual goals forward.

| # | v1.0 | v2.0 | Reason |
|---|---|---|---|
| 1 | Dota 2 Pro Tracker is a major data source (Phases 4 and 11) | Replaced by OpenDota, professional replays and your own replays. Could return only with written permission | Its terms forbid automated access and using its data to build an application, analytics system or ML model [S1] |
| 2 | "Do not assume GSI gives complete enemy state" | A signal-by-signal table of what is available, plus a fallback for each gap (section 4) | While you play, GSI covers your own hero in detail. Enemy items are not sent [S2, S3, S4]. Counter-building has to be designed around that |
| 3 | GSI is treated as safe because it is official | GSI fields pass through a fair-play allowlist | One project reports that GSI also sends enemy smoke, glyph, scan and buyback status, which the game's own UI does not show you [S5]. Using them would be an unfair advantage even though the feed is official |
| 4 | Compliance is a review task | A Green/Amber/Red feature policy enforced in code, with the remaining ban risk stated plainly (section 3) | Valve's public wording on third-party apps is broad [S6] |
| 5 | Overlay in Phase 2 | Dashboard on a second screen or phone first, overlay in Phase 6 | Touches the game less, needs less work, and lets you test the advice before polishing the display |
| 6 | Blueprint arrives in Phase 9 of 13 | Blueprint v1 arrives in Phase 4 and is part of the MVP | It is your main goal, and a useful version needs only the ten heroes and your role |
| 7 | Position 1 and five carry heroes | All five roles at a baseline level, any hero | You asked for a tool that adjusts to your role. An "unsupported hero" screen would fail that |
| 8 | Mistake detection described in general terms | A catalogue of detectors with their signals, triggers and limits (section 8) | A detector that cannot name its input signal cannot be built |
| 9 | Fixed weighted sum for items | Rule out, then measure uncovered threats, then score by what each item adds (section 6) | Stops the engine stacking redundant items or simply recommending the cheapest |
| 10 | GSI setup steps missing | `-gamestateintegration` launch option, auth token, Borderless Window | GSI is off by default without the launch option [S7]. Overlays cannot draw over exclusive fullscreen [S8] |
| 11 | "Bind to localhost" | Localhost plus token, Host and Origin checks | A web page open in your browser can also send requests to localhost |
| 12 | ML in the main path (Phase 11) | Optional, with entry conditions | Rules, statistics and replay review deliver the product. ML should have to beat them |
| 13 | No frame-rate budget | Frame-rate test in Phase 0 and before each release | Valve has reportedly warned that GSI can reduce frame rate [S7] |
| 14 | Screen capture described as "OpenCV" (v2.0: "normal Windows capture") | Named capture and recognition stack with a latency budget (sections 5.6 and 5.7), tested in Phase 0 | Real-time advice needs a measured time limit at each step |
| 15 | Test lists per phase, without stubs, pass criteria or a cumulative run | Every phase is tested alone, then with the earlier phases, then with all previous tests (sections 11.5 to 11.7) | Shows whether a fault is in the new phase or in the connection |

---

## 1. Product definition

A local Windows application that runs beside Dota 2 and:

1. follows your match using permitted information;
2. builds a **match blueprint** at the end of the draft (how your team wins, how the enemy wins, your job, the key timings) and revises it as the game changes;
3. recommends your **next item** from your role, hero, inventory, the enemy lineup and what your team lacks;
4. tells you **what you are doing wrong and what to do instead**, judged by your role's standards;
5. explains the reasoning so that you learn it;
6. reviews the replay afterwards, where full information makes deeper analysis possible.

It never plays, clicks, casts or buys for you.

### 1.1 Your requirements, and what is realistic

| You asked for | How it is delivered | Limit |
|---|---|---|
| Watches my gameplay in real time | GSI feed for your hero, items, gold, cooldowns, position and clock | It sees game data, not your intentions. It cannot see mechanics such as misclicks |
| Tells me what I am doing wrong | Live detectors (section 8) for what is provable live, replay review for the rest | Positioning and fight judgement are mostly post-game, because live data is incomplete |
| Adjusts to my role | Role packs for positions 1 to 5 set the benchmarks, priorities and muted alerts | You confirm your role with one click at the start |
| Suggests items to counter enemies and help my team | Threat-coverage item engine (section 6) | Enemy items are not in GSI. You tap in the important ones, or the engine reasons from enemy heroes alone |
| Draws a blueprint to win this game | Blueprint engine (section 7) | It is a reasoned plan with stated assumptions, not a win predictor |
| Improves my understanding | "Why" on every recommendation, death-screen lessons, habit tracking | |
| Is not mistaken for a hack | Section 3 | The risk can be made low. Nobody except Valve can make it zero |

### 1.2 Principles

- **Rules decide, the LLM explains.** The app is fully useful with the LLM turned off.
- **Unknown stays unknown.** Missing data is never read as zero or "no".
- **Show your working.** Every recommendation carries its evidence and where that came from.
- **One thing at a time.** A coach that talks constantly gets switched off.
- **Fair-play filter before everything else.** Disallowed data is dropped at the door, before it can be logged or used.
- **Patch data is data.** No costs, timings or item names in code.
- **Record everything, replay anything.** Any live bug can be reproduced from a recording.

### 1.3 Non-goals

Memory reading, injection, hooks, network packet inspection, modified game files, input automation (including auto-accept), hidden enemy information, opponent profiling during the draft, and any attempt to avoid or confuse anti-cheat.

---

## 2. What you need to build it

### 2.1 Hardware and software

| Need | Notes |
|---|---|
| Windows 10/11 PC that runs Dota 2 | The one you already play on |
| Second monitor, tablet or phone | Strongly recommended. It is the safest and simplest display |
| Python 3.12+, Node.js LTS, Git, a code editor | All free |
| SQLite | Included with Python |
| Dota 2 launch option `-gamestateintegration` and a GSI config file | Section 5.1 |

### 2.2 Accounts and services

| Service | Needed? | Purpose |
|---|---|---|
| Steam account | Yes | Playing and testing |
| OpenDota API | Yes; a key is optional | Benchmarks, build statistics, replay parsing. Free-tier limits have changed over time, so read the current ones and keep them in config |
| LLM API key | Optional | Better-worded explanations and post-game summaries |
| Code-signing certificate | Only if you distribute it | Reduces Windows SmartScreen warnings |

### 2.3 Skills and people

- **Python** (async services, data modelling, tests): the largest share of the work.
- **React + TypeScript**: moderate, for one dashboard.
- **Dota knowledge**: the scarcest input. Item and blueprint rules are only as good as the person reviewing them. Find at least one player well above your own rank to review the golden scenarios (section 11.2).
- **Machine learning**: not needed for the MVP.

### 2.4 Look at what already exists first

Similar tools already exist. Run them for an evening before you write code.

| Project | Why look | Licence |
|---|---|---|
| DotaAssistant (`elieabouaad/DotaAssistant`) | Python, GSI, voice timers, overlay, post-game reviews. Closest to this stack | MIT |
| dota-coach (`damaso1123/dota-coach`) | Rust. Documents GSI limits honestly and validates its data file | MIT |
| dota-coach (`chinzorigts/dota-coach`) | Rules plus LLM, dashboard and phone view | Not stated, so read but do not copy |
| DotAIBuffBot (`seeyoul8r/dotaibuff_bot`) | Best notes found on real GSI minimap and draft data | Check before reuse |
| WiseDraft, Highground, DotaPocket | Finished products to compare against | Closed |

**Decision to record in Phase 0:** build fresh, or fork DotaAssistant. Forking saves the plumbing. Building fresh gives you the role packs, blueprint and replayable core as designed here. Your product's distinct value is the role-aware blueprint, the auditable reasoning and the learning loop. Timers and popular builds are already well covered.

---

## 3. Staying on the right side of Valve

### 3.1 The honest position

- In February 2023 Valve permanently banned over 40,000 accounts, using a trap placed in internal client data that only cheats would read. It also warned that running **"any application that reads data from the Dota client"** while playing can lead to a permanent ban [S6].
- GSI is different in kind: it is Valve's own feature, and the game sends the data to you. Several public tools rely on it.
- However, this research found **no published Valve statement that exempts GSI coaching apps**. Even a commercial GSI coach tells its users that it is not approved by Valve and cannot promise future rulings [S9].
- Valve has acted against tools for what they *do* as well as how they work. Overplus users were banned [S10], and Valve hid player profiles during the draft, which ended draft-scouting tools [S11].

So the goal is to be **clearly not a cheat, in both method and effect**. Never tell yourself or your users that the app is "VAC-safe" or "approved".

### 3.2 Feature policy

Every feature and every input field has a colour. The colours live in one file, `policy.yaml`, and are enforced by the ingestion filter and by tests.

| Tier | Meaning | Contents |
|---|---|---|
| **Green** | On by default | Your own hero, items, gold, cooldowns and position from GSI. Clock-based timers from public rules. Anything you type in. Dashboard on a second screen. Post-game replay analysis |
| **Amber** | Off by default. Each needs a written decision after checking current Valve rules, and has its own switch | Overlay over the game. Enemy markers from the GSI minimap block. "Last seen" memory for enemies. Screen capture of the draft or HUD. Draft suggestions |
| **Red** | Never built | Everything in section 1.3. Any GSI field about the enemy that your own screen does not show, including reported smoke, glyph, scan and buyback status |

**The test for any new idea:** could an attentive player sitting at this PC know this right now, just from the screen and sound? If not, it is Red.

### 3.3 Rules of construction

1. The app never opens a handle to the Dota process and never touches its files. The single exception is adding one GSI config file to the folder meant for it, with your consent.
2. Unknown GSI fields are **dropped by default**. A patch that adds new data cannot silently leak it into advice.
3. Red fields are removed before logging, so they never reach recordings or training data.
4. No input-simulation library is allowed in the dependency list. CI fails if one appears.
5. The app does nothing to hide itself: normal process name, normal window, no obfuscation.
6. A kill switch turns off all live features instantly. If a new patch or Valve statement appears, live mode stays off until you re-confirm the policy.
7. Post-game mode works without live mode, so the product survives if Valve ever restricts GSI.

### 3.4 Safe rollout order

Recorded fixtures → hero demo → private lobby with bots → unranked, dashboard only → ranked, dashboard only → Amber features one at a time.

- Do not test on a second matchmaking account. Smurfing is itself against the rules.
- Before ranked use, re-read the Steam Subscriber Agreement (section 4, online conduct and cheating) and recent Dota 2 news posts, and note the date in the decision log.
- Ask Steam Support or Valve directly. You may get no useful answer, but record that you asked.
- Leagues and tournaments have their own, usually stricter, rules. Turn the app off for them.

---

## 4. What the app can actually know

This table drives the whole design. Items marked **Verify** come from public projects or general GSI knowledge and must be confirmed with your own recordings in Phase 0. GSI is thinly documented, and public sources disagree in places.

| Signal | Live source | Status | If unavailable |
|---|---|---|---|
| Clock, game state, day/night, pause | GSI `map` | Expected, Verify | App cannot run live |
| Your hero, level, health, mana, status effects, position | GSI `hero` | Expected, Verify | |
| Your gold, last hits, denies, GPM, XPM, K/D/A | GSI `player` | Expected, Verify | |
| Your abilities, items, stash, cooldowns, charges, TP scroll | GSI `abilities`, `items` | Expected, Verify | |
| Your buyback cost and cooldown | GSI `hero` | Expected, Verify | |
| Your team's buildings | GSI `buildings` | Own side only [S4] | |
| Enemy towers | None confirmed | **Gap** | One tap on the dashboard |
| Allied and enemy **heroes** | GSI `draft` or `minimap` | Reported, but unreliable during the draft [S3, S4] | Hero picker on the dashboard |
| Visible enemy positions | GSI `minimap` | One project reports this [S4], two others say no enemy positions or data are sent [S2, S3]. **Amber, Verify** | Map-risk advice stays off |
| **Enemy items** | Not in GSI [S2, S3, S4] | **Gap** | One-tap entry. Later, optional reading of the HUD when *you* click an enemy |
| Enemy gold, levels, cooldowns | Not available [S2] | **Never estimated as fact** | Shown as unknown |
| Allied items | Not confirmed | **Gap** | One-tap entry |
| Roshan and Aegis | GSI events or `map` | Reported, unconfirmed [S2, S5] | One-tap "Roshan died" starts the timer |
| Game mode (Turbo or normal) | Not reported by GSI [S5] | **Gap** | Asked at match start |
| Your role | Not in GSI | You choose | Suggested from hero and recent matches |
| Everything, for all ten players | Replay, after the match | Available once parsed | |

### 4.1 Four kinds of fact

Every value in the system is labelled with one of these, and the UI shows the difference:

- **Observed**: from GSI or the permitted screen region.
- **Entered**: you typed or tapped it.
- **Derived**: calculated from observed facts, such as CS per minute.
- **Assumed**: typical behaviour, such as "this hero usually buys X by now". It always reads as an assumption and can never trigger an urgent alert.

### 4.2 Make manual entry almost free

Manual entry closes the largest gap, so it deserves proper design:

- After the draft, a **confirm screen** shows ten hero slots and your role, prefilled where possible.
- Each enemy portrait has 6 to 8 **decision-changing item buttons** for that hero: the items that would actually change your build.
- When you die, the dashboard shows "Anything new on them?" with those buttons.
- Entries carry a time and can be undone. If you never enter anything, advice still works from heroes alone and says so.

---

## 5. Architecture

``` mermaid
flowchart TB
    DOTA[Dota 2 client] -->|GSI HTTP POST| RX[Receiver]
    USER[Your taps: role, heroes, enemy items] --> FACTS
    RX --> FILTER[Fair-play filter]
    FILTER --> REC[Recorder]
    FILTER --> FACTS[Match state reducer]
    PACK[Patch pack: heroes, items, timings] --> ENGINES
    STATS[Build and benchmark statistics] --> ENGINES
    FACTS --> ENGINES
    subgraph ENGINES[Engines]
        BP[Blueprint]
        IT[Items]
        DT[Mistake detectors]
        TM[Timers]
    end
    BP --> IT
    BP --> DT
    ENGINES --> ATT[Attention manager]
    ATT --> UI[Dashboard, voice, optional overlay]
    ATT --> TXT[Explanation: templates, optional LLM]
    TXT --> UI
    REC --> REVIEW[Post-game review]
    REPLAY[Parsed replay from OpenDota] --> REVIEW
    REVIEW --> HABITS[Habit tracker]
    HABITS --> ATT
```

The blueprint feeds the item engine and the detectors. "What wins this game" therefore shapes "what to buy" and "what counts as a mistake".

### 5.1 GSI setup

1. Steam → Dota 2 → Properties → Launch Options: add `-gamestateintegration`.
2. Create `...\steamapps\common\dota 2 beta\game\dota\cfg\gamestate_integration\gamestate_integration_aicoach.cfg`:

``` text
"AI Coach"
{
    "uri"        "http://127.0.0.1:47630/gsi"
    "timeout"    "5.0"
    "buffer"     "0.5"
    "throttle"   "0.5"
    "heartbeat"  "10.0"
    "auth"
    {
        "token"  "GENERATED_AT_INSTALL"
    }
    "data"
    {
        "provider"   "1"
        "map"        "1"
        "player"     "1"
        "hero"       "1"
        "abilities"  "1"
        "items"      "1"
        "buildings"  "1"
        "events"     "1"
        "draft"      "1"
        "minimap"    "0"
    }
}
```

3. Restart Dota 2. `minimap` stays at `0` until its Amber decision is made. For the Phase 0 investigation, turn it on only in demo or bot games.

The installer finds the Steam library folder, shows the file it will write, asks first, and removes it on uninstall.

### 5.2 Runtime design

- **One Python process** (FastAPI, asyncio) holds the receiver, state, engines and WebSocket. No microservices. Post-game work and LLM calls run outside the hot path.
- **The receiver only** checks the token, size-limits, filters, timestamps, queues and replies.
- **Newest state wins.** If the engines fall behind, older snapshots are skipped for advice but still recorded.
- **The reducer is a pure function:** `(state, input) → (new state, events)`. The clock is passed in, never read. The same recording therefore always gives the same advice.
- **The recorder** writes compressed, filtered snapshots per match, with the Steam ID replaced by a local alias.
- **The replayer** feeds a recording back at 1x to 50x speed. This is the main development tool.
- **The dashboard** is served by the same process and opens in any browser. Phone access is off by default. When on, it needs a pairing code and never exposes the GSI route.

### 5.3 Match lifecycle

`idle → draft → confirm → playing ⇄ paused → post-game`, plus `stale` when updates stop and `unsupported` for modes the app does not coach.

Cases that need an explicit test:

- app started mid-match, and Dota crash or reconnect;
- pause, including long pauses (no alert timers may run);
- `match_id` of 0 in test games;
- **spectating**: GSI then contains all ten players, so live coaching must switch off completely;
- items moved between slots, backpack and stash (not a purchase), and combined components (not a sale);
- heroes with changing abilities or several units: Rubick, Morphling, Invoker, Meepo, Arc Warden, Lone Druid;
- unknown hero or item after a patch, such as a newly released hero;
- hero swaps after the draft, and role swaps mid-game;
- Turbo, where all timing benchmarks differ.

### 5.4 Security and privacy

- Bind to `127.0.0.1`, require the GSI token, reject unexpected `Host` headers, check `Origin` on WebSockets and state-changing requests, and cap the body size.
- API keys live in Windows Credential Manager.
- LLM requests contain match facts only: no Steam ID, player names or chat.
- Recordings are deleted after a set period (default 30 days). One button exports or deletes everything.
- If an Electron overlay is built: context isolation and sandbox on, Node integration off, local content only.

### 5.5 Repository layout

``` text
dota-ai-coach/
├── core/                    # Python package
│   ├── ingest/              # receiver, fair-play filter, recorder, replayer
│   ├── vision/              # capture, crops, icon matching (separate process)
│   ├── state/               # models, reducer, lifecycle
│   ├── knowledge/           # patch pack loader and validation
│   ├── blueprint/
│   ├── items/
│   ├── detectors/           # one file per detector
│   ├── attention/           # priority, cooldowns, quiet times
│   ├── explain/             # templates and LLM adapter
│   ├── review/              # post-game and habits
│   └── api/                 # HTTP and WebSocket
├── dashboard/               # React + TypeScript
├── overlay/                 # Phase 6, optional
├── packs/
│   ├── patch/7.42a/         # heroes, items, timings, tags
│   └── roles/               # pos1.yaml ... pos5.yaml
├── policy.yaml              # Green / Amber / Red fields and features
├── tools/                   # capture, pack builder, statistics builder
├── tests/
│   ├── fixtures/            # recorded and synthetic matches
│   ├── contracts/           # saved examples of each contract, used as stubs
│   ├── phases/              # phase_0 ... phase_10, each with standalone/ and integration/
│   └── scenarios/           # golden scenarios
└── docs/decisions/
```

The dependency rule is enforced in CI: engines may import `state` and `knowledge`, never `ingest`, `api` or each other's internals.

### 5.6 Screen capture

GSI remains the primary source: it is exact and needs no recognition. The screen fills only the gaps GSI leaves, and stays Amber (section 3.2).

| Part | Choice | Why |
|---|---|---|
| Capture | **Windows Graphics Capture (WGC)**, through the `windows-capture` library | Captures only the Dota window, through a documented Windows feature. No injection or game hook |
| Fallback | `DXcam` (Desktop Duplication) | Captures the whole monitor, so other windows and our own overlay can get in the way. Use it only if WGC tests worse |
| Hero and item recognition | **OpenCV**: crop, shrink, normalised comparison against known icons | A small, fixed set of images. Fast on the CPU, and each match has a score |
| Numbers | Digit templates, only if needed | Faster and more predictable than general OCR |
| Not used live | LLM vision, general OCR, large detection models, GDI screenshots | Too slow, too variable, or competes with Dota for the GPU |

**What is read, and when**

| Region | When | Rate | Accept when |
|---|---|---|---|
| Hero portraits | Draft and the first minute | 2 per second, then stop | 3 matching frames, or you confirm |
| Selected enemy's item bar | Only while *you* have an enemy selected | 5 to 10 per second | 2 matching frames |
| Minimap | Not read | | Separate Amber decision |

**Rules**

- Crop first and process only the crop. Discard the rest of the frame at once, and never save full frames by default.
- Skip recognition when the crop has not changed.
- Accept a match only if it beats the second-best by a set margin. Otherwise report "unknown".
- Run capture in its own process at below-normal priority, keeping only the newest frame. If it stalls, GSI advice continues.
- Regions are stored relative to resolution, aspect ratio and HUD scale, with a one-time calibration check.
- Dota runs in Borderless Window. Windows may draw a coloured border around a captured window. Newer versions let an app request its removal [S13].
- Test with alternative hero portraits, dimmed or cooldown item icons, HDR and colour-blind settings. These break recognition more often than speed does.

**First measurement.** Matching 10 portraits against 130 heroes took 0.7 ms (99th percentile 0.9 ms). Matching 9 item icons against 400 items took 0.8 ms (1.2 ms). This was one CPU thread on a cloud machine with synthetic images. It shows that matching speed is not the constraint. It does **not** measure capture time or accuracy on real Dota screens, which Phase 0 must do.

### 5.7 Latency budget

| Step | GSI path | Screen path |
|---|---|---|
| Wait for data | 100 to 500 ms (GSI `buffer` and `throttle`) | 100 to 200 ms (sampling at 5 to 10 per second) |
| Capture and copy the crop | none | target under 20 ms |
| Recognise | none | target under 5 ms |
| Confirm over 2 frames | none | 100 to 200 ms |
| State, engines, attention manager | target under 50 ms | target under 50 ms |
| Display | target under 50 ms | target under 50 ms |
| **Total** | **about 0.2 to 0.6 s** | **about 0.4 to 0.5 s** |

- The largest delay on the GSI path is a setting. Start at `0.5`, then test `0.1` in Phase 0 and keep the lowest value that does not cost frame rate.
- Urgent alerts use templates and rules only. The LLM is never waited for.
- Every message records its source time, so the real end-to-end delay is measured in each match. Advice older than its limit is dropped, not shown late.
- Item and blueprint advice does not need this speed. Correctness matters more there.

---

## 6. Item engine

### 6.1 Data behind it

**Patch pack.** Built from open game data such as `dotaconstants`, plus hand-written tags. Every record carries the patch it was checked against. Patch 7.42 shows why this matters: it removed Javelin and Khanda, changed the recipes for Monkey King Bar and Butterfly, and moved the Tormentor to 15:00 [S12]. Hard-coded advice from the previous patch would now be wrong.

**Capability tags on items**, for example: `spell_immunity`, `strong_dispel`, `basic_dispel`, `accuracy`, `break`, `heal_reduction`, `armor`, `armor_reduction`, `magic_barrier`, `save_ally`, `save_self`, `catch`, `wave_clear`, `detection`, `mobility`.

**Threat tags on heroes**, for example: `evasion`, `key_passive`, `high_sustain`, `magic_burst`, `physical_burst`, `chain_stun`, `pierces_immunity`, `invisibility`, `illusions`, `elusive`, `summons`. Each has a strength from 0 to 3 for early, mid and late game.

**Build statistics.** From OpenDota, by hero, role where it can be determined, rank bracket and patch. Sample size is always stored.

### 6.2 How a recommendation is made

1. **Rule out.** Already owned, cannot be built this patch, no slot, pointless on this hero (vetoes), or conflicts with an owned item.
2. **Measure needs.** Combine the enemy threat tags. Raise the weight when there is evidence: an enemy item you entered, or a hero who keeps killing you. Add what your team lacks and what the blueprint requires.
3. **Subtract what is already covered** by your current items and hero abilities. What remains is the *unmet need*.
4. **Score each candidate**, with every term scaled 0 to 1:

``` text
score = w_fit      * hero_role_build_fit        (statistics, shrunk toward neutral for small samples)
      + w_threat   * unmet_threat_covered       (marginal, so a second item of the same kind earns little)
      + w_team     * unmet_team_need_covered
      + w_timing   * value_at_expected_finish   (is it still good when it completes?)
      + w_plan     * blueprint_alignment
      - w_delay    * cost_of_delaying_core_item
```

5. **Estimate the finish time** from your gold and recent income: "about 3 minutes at your current pace".
6. **Compare with not buying.** Late in the game, "keep buyback gold" competes as its own option.
7. **Explain.** The terms that decided it become the explanation. If the top two are close, say so and give the condition that separates them.

Weights live in the role pack. Position 5 weights team need and saves heavily, and position 1 weights fit and timing.

### 6.3 Output

``` json
{
  "id": "rec-0192",
  "kind": "item",
  "action": {"type": "buy_next", "item": "black_king_bar"},
  "headline": "Black King Bar next",
  "why": [
    {"text": "Three enemies have long disables", "fact": "observed", "ref": "lineup"},
    {"text": "You have no dispel or immunity yet", "fact": "observed", "ref": "inventory"},
    {"text": "Your plan depends on hitting freely in the first fight", "fact": "derived", "ref": "blueprint.v3"}
  ],
  "against": [
    {"text": "It slows your farm. If they stop fighting, a damage item is better", "fact": "derived", "ref": "timing"}
  ],
  "alternatives": [{"item": "manta", "choose_if": "silences and slows matter more than stuns"}],
  "component_next": "ogre_axe",
  "eta_seconds": 170,
  "strength": "strong",
  "unknowns": ["No enemy items entered"],
  "patch": "7.42a",
  "rules_version": "items-1.4",
  "expires_at_game_time": 1410
}
```

`strength` is a band: strong, moderate or close call. v1.0's figures such as `0.82` imply a calibration that does not exist yet. Percentages return only if they are later measured and shown to be accurate.

### 6.4 Two statistical traps

- **Winning items are not always the cause of winning.** Luxury items show high win rates because players who are already ahead buy them. Compare only among players in a similar gold and time position, and never rank on raw win rate.
- **High-level builds assume high-level teammates.** Take benchmarks from your own bracket and the one or two above it. Professional builds are for learning, not for direct instruction.

---

## 7. Match blueprint

This is the centre of the product. It is one page, readable in ten seconds, and always answers: *how do we win, how do they win, what is my job now, what comes next?*

### 7.1 Version 1, built at the end of the draft

Inputs: ten heroes, your role, the patch pack.

1. **Profile both teams** on initiation, lockdown, saves, wave clear, tower damage, teamfight, pick-off, Roshan speed, scaling, and strength by period (0–10, 10–20, 20–30, 30–40 and 40+ minutes).
2. **Compare the strength curves** to find your windows and theirs.
3. **Score win-condition templates.** Start with eight: *deathball push, teamfight combo, pick-off and choke, split push, protect the carry, tempo snowball, Roshan control, outscale and defend*. Each states its requirements, its actions by phase, what breaks it, and signs that it is failing.
4. **Choose** a primary plan and a backup. Do the same for the enemy, giving "what we must deny".
5. **Translate to your role.** The same plan gives a position 1 an item timing and a position 5 a smoke, ward or save task.

### 7.2 Live revision

Re-evaluate on events, not on every update:

- a key item is finished, or is late by a set margin;
- a tower or barracks falls, or Roshan dies;
- the kill score swings sharply;
- you die twice within a few minutes;
- you enter an enemy item that changes the plan;
- a time window opens or closes.

**Stability rule:** the primary plan changes only if the alternative is clearly better for a sustained period, or a hard trigger fires. The UI then shows what changed and why. A plan that flips every minute is useless.

### 7.3 Example

Illustrative only. Hero and item details must be checked against the current patch.

``` json
{
  "version": 3,
  "game_time": "19:20",
  "you": {"hero": "sven", "role": 1},
  "we_win_by": {
    "plan": "teamfight_combo",
    "text": "Magnus gathers them, you hit everyone at once. Take fights near towers.",
    "needs": ["Magnus ultimate ready", "Your immunity item", "You arrive after the initiation"]
  },
  "they_win_by": {
    "plan": "outscale",
    "text": "Phantom Assassin gets a long, quiet game.",
    "deny": "Do not trade farm evenly past their next big item"
  },
  "your_job_now": "Finish the immunity item, farming the lane closest to your team",
  "next_window": {"opens_when": "immunity item complete and Magnus ultimate ready", "do": "Force a fight at the mid tower"},
  "do_not": ["Start fights yourself", "Farm the far lane when no teammate is near"],
  "backup": {"plan": "protect_the_carry", "if": "Two lost fights in a row"},
  "changed_because": "Your first item was late, so the fight window moved back",
  "assumptions": ["Phantom Assassin's items are unknown"]
}
```

---

## 8. Finding mistakes

### 8.1 The rule

A live alert needs all four: **an observed signal, a role standard, a better action you can take now, and enough confidence**. Anything less goes to the post-game review.

### 8.2 Live detectors

| Detector | Signal | Says | Roles |
|---|---|---|---|
| No TP scroll | TP slot empty past the laning stage | "Buy a TP" | All |
| Unspent gold | Gold above the next component's cost for a sustained time | "You can buy X now" | All |
| Dead with gold | You are dead and can afford a component | "Buy before you respawn" | All |
| Unspent ability point | Level versus points used (special cases for Shard and Scepter) | "Level X" | All |
| CS behind pace | Last hits against your bracket's benchmark for hero and role | One specific fix, not "farm more" | 1, 2, 3 |
| Item timing slipping | Expected finish against benchmark | What to skip or farm to recover | 1, 2, 3 |
| No buyback | Late game, gold below buyback cost, about to spend | "This purchase costs you buyback" | All, strictest for 1 and 2 |
| Ultimate unused | Ready for a long time while your team fights | "Look for a fight or pressure a tower" | By hero |
| Staying at low health | Low health and mana, regen available and unused | "Use regen or go back" | All |
| Repeated deaths | Several deaths in a short time | Changes the plan and suggests a safer area | All |
| Key item idle | Active item ready but unused across several fights | "Your X was ready last fight" | All |
| Smoke or wards not placed | Held in your inventory for a long time | "Place the ward at the next objective" | 4, 5 |
| No save item by timing | Lineup needs saves, none owned | Item recommendation | 4, 5 |
| Window open, still farming | Blueprint window open, you are far from your team | "Your window is open. Join the next fight" | All |

Detectors that need enemy positions, such as "you are farming alone and four enemies are missing", are **Amber** and stay off unless that decision is approved.

### 8.3 Role packs

One file per position. The same event is judged differently: at 12 minutes, low last hits is a problem for position 1 and irrelevant for position 5.

``` yaml
role: 5
priorities: [lane_partner_survival, vision, saves, smoke_timing, own_items]
benchmarks: {last_hits: ignore, first_save_item: from_statistics}
item_weights: {fit: 0.15, threat: 0.20, team: 0.35, timing: 0.10, plan: 0.20}
detectors:
  cs_behind_pace: {enabled: false}
  wards_in_inventory: {enabled: true, after_seconds: 90, priority: high}
review_focus: [vision_uptime, deaths_before_fights, stacks]
```

Hero notes override role defaults where needed. A hero without notes uses role defaults plus its tags, so **every hero works from the first day**, and gets sharper as notes are added.

### 8.4 Post-game review

The replay contains all ten players, so this is where deeper judgement belongs:

- the three moments that mattered most, each with time, what happened, and a better option;
- every death: was it avoidable, and what did you know *at that moment*;
- farm gaps: minutes with little income and where you were;
- fights: arrival time, abilities unused, target choice;
- items: when each mattered, and what the actual enemy items suggest in hindsight;
- blueprint against reality: was the plan right, and did you follow it;
- which live alerts were right, wrong or missed. This is how the coach itself improves.

**Avoid hindsight bias:** always separate "wrong given what you could know" from "unlucky".

### 8.5 Learning loop

- Track a small set of habits, such as deaths while the plan said farm, TP uptime, and unspent gold.
- Pick **one focus habit** at a time. Live alerts lean toward it, and the rest go quieter.
- Compare like with like: same role, similar heroes, enough games. Say "not enough games yet" when that is true.
- As a habit improves, its alert fades. The aim is for you to need the tool less.

---

## 9. Delivering advice without distracting you

| Channel | Use |
|---|---|
| Dashboard | Blueprint, next item, timers, enemy item buttons. Always visible |
| Voice | Short, urgent or time-based calls. Uses Windows built-in speech |
| Overlay (Amber) | One line: next item and current job |
| Death screen | The teaching moment: one lesson, with the reason |

**Attention rules**

- One live message at a time. By default no more than one unprompted message per minute, excluding timers you enabled.
- Silent while you are fighting: health changing quickly, or several abilities used in a few seconds.
- The same advice is not repeated unless something changed. After two ignored alerts of one kind, it moves to the review.
- Every message expires. Old advice is worse than none.
- If data is stale, the app says so and stops advising.
- Three modes: *Quiet* (blueprint and items only), *Normal*, *Training* (adds focus-habit coaching).

### 9.1 Where the LLM fits

- **Used for:** wording the blueprint, death-screen lessons, post-game summaries, and answering "why?" when you ask.
- **Not used for:** choosing items, detecting mistakes, or anything needed within a few seconds.
- It receives a finished decision plus its evidence, and returns a fixed JSON structure.
- **Validation:** any hero, item, number or time not in the supplied evidence causes rejection, and the template text is shown instead.
- Timeout, monthly spending cap, and response caching. Every message has a template version, so nothing breaks offline.
- Avoid running a local model on your gaming GPU during a match, because it competes with Dota for resources. Local models are fine after the game.

---

## 10. Development phases

Each phase ends in something you can use or a decision you can make. Do not start a phase until the previous exit gate passes. The matching tests are in section 11.6. Sizes are relative: S, M, L.

### Phase 0: Prove it is possible (S)

1. Install and try the existing tools in section 2.4. Decide whether to fork or build.
2. Write a small capture script. Record a hero demo and at least three bot games, with different heroes, both sides and different roles.
3. Fill in section 4 with **confirmed / absent / unreliable** for every signal, including the minimap block.
4. Write `policy.yaml` from the real field list. List any enemy field your screen does not show and mark it Red.
5. Measure frame rate on the same scene with GSI off, on, and on with the app running.
6. Compare WGC and DXcam on your PC: capture time, CPU use and frame-rate loss. Test icon matching on your own bot-game screenshots.
7. Repeat the frame-rate test with GSI `buffer` and `throttle` at `0.5` and `0.1`.
8. Read the current Valve rules and OpenDota terms, and log the date and your conclusions.

**Exit gate:** hero, inventory, gold and clock are reliable. Average frame-rate loss is acceptable to you (suggested limit 3%). You have accepted the remaining ban risk in writing. If any of these fail, build the post-game coach only.

### Phase 1: Core pipeline (M)

Receiver, fair-play filter, recorder, replayer, state reducer, match lifecycle, CI.

**Exit gate:** a recorded match replays to an identical final state every time. All section 5.3 cases have tests. Injecting a Red field has no effect on state, logs or output.

### Phase 2: Knowledge and dashboard (M)

Patch pack builder and validation, hero and item tags, benchmark statistics from OpenDota with caching, dashboard with live state, confirm screen, timers.

**Exit gate:** every hero and item in the current patch resolves. Recipes add up. Unknown IDs show as unknown without crashing. You can play a bot game with the dashboard beside you.

### Phase 3: Item engine (L)

Sections 6.1 to 6.4, enemy item buttons, and item weights for all five roles.

**Exit gate:** all item scenarios pass with zero veto violations. The advice changes sensibly when the enemy lineup, your role or an entered item changes. Your reviewer rates at least 80% of sampled recommendations as reasonable.

### Phase 4: Blueprint v1 (M)

Team profiles, eight win-condition templates, role translation, live revision.

**Exit gate:** your reviewer agrees with the primary or backup plan in at least 75% of 40 varied drafts. No plan flips more than once in ten minutes without a hard trigger in recorded games.

> **MVP complete.** It adjusts to your role, recommends counter items, and draws a live blueprint for any hero. Play at least 20 games with it before continuing, and let what annoyed you set the order of the next work.

### Phase 5: Live mistake coaching (M)

Detectors, role packs in full, attention manager, voice, and a "useful / not useful" button.

**Exit gate:** at least 80% of alerts in reviewed recordings are correct. The message limit is never exceeded. In your own ratings, useful outnumbers not useful by at least 3 to 1.

### Phase 6: Explanations and optional overlay (M)

LLM adapter with validation and templates. Overlay as a separate, click-through, always-on-top window, only after its Amber decision. It needs Borderless Window mode. Compare Electron with a lighter shell such as Tauri on memory use and frame rate before choosing.

**Exit gate:** no unsupported claim in 200 generated explanations. The app behaves identically with the LLM off. Frame-rate limit still met.

### Phase 7: Post-game review and habits (L)

Match import and parse requests through OpenDota, review page, habit tracking, focus habit. Add a local replay parser only if OpenDota proves insufficient.

**Exit gate:** every finding links to a time in the match. Deleting your data works. Trends stay hidden until there are enough comparable games.

> Phase 7 does not depend on live mode. Move it ahead of Phase 5 if Phase 0 raises compliance doubts.

### Phase 8: Screen reading (L, Amber)

Built to the design in section 5.6, in two steps:

- **8a, draft portraits.** Saves you entering heroes every match. It may be moved forward to straight after the MVP once its Amber decision is approved.
- **8b, item bar of an enemy you select.** Fills the enemy-items gap without typing.

**Exit gate:** at least 98% correct on at least 500 crops from your own games, at your resolution, with wrong answers under 0.5% (the rest being "unknown"). Section 5.7 targets met. Frame-rate limit still met. You can always correct a reading.

### Phase 9: Release quality (M)

Signed installer, clean uninstall including the GSI file, updates, database migration with backup, crash recovery, patch-day workflow, plain-language fair-play page. Needed only if other people will use it.

### Phase 10: Machine learning (optional)

Start only when there are thousands of parsed, permitted matches, a specific question the rules answer badly, and a measured baseline. Begin with gradient-boosted trees. Split data by match and by patch, check calibration, and run silently beside the rules before showing anything. Good first question: which item, among those reasonable here, do stronger players buy next?

---

## 11. Quality

### 11.1 Tests

| Test | Proves | Runs |
|---|---|---|
| Unit | Each rule, detector and transformation | Every change |
| Policy | Red data cannot enter, and no input or memory libraries are present | Every change |
| Replay | The same recording gives the same advice | Every change |
| Golden scenario | Advice is sensible in known situations | Every engine or pack change |
| Pack validation | The patch data is complete and consistent | Every patch |
| Live smoke | A real bot game works end to end | Before release, and after every Dota update |
| Performance | Latency, memory and frame rate | Before release |

### 11.2 Golden scenarios

Each has a state, role, patch, acceptable answers, **forbidden answers** and a reason. They are added in Phases 3 to 5. Start with 40: at least six per role, plus edge cases. Examples:

1. Position 1 Sven against three long disables, no immunity item.
2. Position 1 against high evasion, with enough lockdown on the team already.
3. Position 1 ahead in farm, team wants to fight, key item one minute away.
4. Position 2 with an early lead and a lineup that fades late.
5. Position 3, enemy heals heavily, nobody on your team has heal reduction.
6. Position 3, team has no initiation.
7. Position 4, enemy invisibility, no detection on the team.
8. Position 5, your carry is being killed first in every fight.
9. Position 5 with very little gold: the cheap useful item beats the ideal one.
10. Any role late in the game: finishing the item would remove buyback.
11. Any role, no enemy items entered: advice must state the assumption.
12. Same state, five roles: five different and appropriate answers.
13. The enemy hero that defines the counter item is swapped out: the advice must change.
14. Unknown hero after a patch: advice degrades and does not crash.

### 11.3 Targets

| Measure | Target |
|---|---|
| Receiver reply | under 20 ms |
| Update received to dashboard change | under 200 ms |
| Real delay from game event to advice | under 0.6 s, see section 5.7 |
| App CPU in a match | under 3% average |
| App memory without overlay | under 300 MB |
| Average frame-rate loss | under 3% |
| Recovery after Dota reconnect | next GSI message |

These are starting targets. Replace them with measured values in Phase 0.

### 11.4 Patch day

1. The app detects a new game version and marks its data **outdated**. Item and timing advice carries a warning.
2. Rebuild the pack and review the diff: removed items, changed recipes, changed timings, new heroes.
3. Review the tags for anything that changed.
4. Run pack validation and scenarios.
5. Record one bot game and compare its GSI fields with the last recording. New fields stay blocked until classified.
6. Statistics are blended from the old patch, marked as such, until there are enough new games.

### 11.5 How phase testing works

Every phase is tested in three stages, always in this order:

| Stage | Question | Inputs |
|---|---|---|
| **A. Standalone** | Does this phase work by itself? | Stub inputs only. No other phase's code runs, and Dota is not needed unless the test is marked *manual* |
| **B. Integration** | Does it work with the real earlier phases? | Real output from the earlier phases, driven by recorded matches |
| **C. Regression** | Did it break anything that worked before? | Every automated A and B test from all earlier phases, run again |

A phase is finished only when A, B and C pass **and** its exit gate in section 10 is met.

**What makes standalone testing possible.** Phases exchange data only through versioned contracts: `MatchState`, `Event`, `PatchPack`, `Recommendation`, `Blueprint` and `Alert`. Each contract has a set of saved example files. A phase's standalone tests read those examples in place of the earlier phase. A contract test checks that the real earlier phase still produces data of the same shape, so the stubs cannot drift from reality.

**Which phases connect**

| Phase | Replaced by stubs in stage A | Real phases used in stage B |
|---|---|---|
| 0 Feasibility | Nothing to replace | None. Its recordings become the test data for all later phases |
| 1 Pipeline | GSI messages (synthetic) | 0 |
| 2 Knowledge and dashboard | `MatchState`, OpenDota responses | 0, 1 |
| 3 Items | `MatchState`, small patch pack, statistics, fixed blueprint | 0, 1, 2 |
| 4 Blueprint | Lineups, small patch pack, `Event` list | 0, 1, 2, 3 |
| 5 Live coaching | `MatchState` sequences, fixed blueprint, fixed recommendations | 0 to 4 |
| 6 Explanations and overlay | `Recommendation`, `Blueprint`, fake LLM | 0 to 5 |
| 7 Review and habits | Saved OpenDota matches, saved alerts | 0 to 6 |
| 8 Screen reading | Saved screenshots | 0 to 7, or 0 to 4 if step 8a is moved forward |
| 9 Release | Clean Windows virtual machine | All built phases |
| 10 ML | Fixed dataset | 2, 3, 7 |

**Shared test data**

| Set | Contents | Created in |
|---|---|---|
| `F-SYN` | Hand-written GSI messages: valid, broken, oversized, missing fields, Red fields | 1 |
| `F-REC` | At least 4 recordings: one hero demo and three bot games. Grows with every bug found | 0 |
| `F-EDGE` | One short recording or synthetic sequence per case in section 5.3 | 1 |
| `F-PACK` | A tiny patch pack of 12 heroes and 30 items that never changes | 2 |
| `F-DRAFT` | 40 varied drafts with the reviewer's opinion | 4 |
| `F-GOLD` | The 40 golden scenarios from section 11.2 | 3, extended in 4 and 5 |
| `F-OD` | Saved OpenDota responses, including errors and unparsed matches | 2 |
| `F-IMG` | Labelled crops from your own games, at least 500 | 8 |

**Commands**

``` text
python tools/test.py --phase 3 --stage standalone     # stage A for phase 3
python tools/test.py --phase 3 --stage integration    # stage B for phase 3
python tools/test.py --through 3                      # stage C: everything up to phase 3
```

CI runs `--through` the current phase on every change. *Manual* tests need a person or a running Dota client. They are run at each phase gate, and the result is saved in `docs/test-reports/`.

**When something fails**

1. A stage B failure blocks the phase, even if stage A is green.
2. Find the earliest phase that gave wrong output and fix it there, never with a workaround in the later phase.
3. Save the failing input as a new permanent test before fixing it.
4. If a contract changes, update its version and examples, then rerun stage A for every phase that uses it.

**Frame-rate method, used wherever a test says "frame rate".** Use the same hero demo scene and settings, 5 minutes per run, three runs per condition in alternating order. Record with a frame-time tool such as PresentMon. Compare the median average frame rate and the slowest 1% of frames.

---

### 11.6 Test plan by phase

IDs read as phase, stage, number: `P3-B2` is phase 3, integration test 2.

#### Phase 0: Feasibility

**A. Standalone (all manual)**

| ID | Test | Pass when |
|---|---|---|
| P0-A1 | Start a hero demo with GSI configured | Messages arrive at the capture script within 10 seconds |
| P0-A2 | Remove the launch option and repeat | No messages arrive, which proves the setup instructions are complete |
| P0-A3 | Compare hero, level, health, gold, items and clock with the screen at 20 paused moments | All 20 match |
| P0-A4 | Buy, sell, move, combine and drop items | Each change is visible in the recording and can be told apart |
| P0-A5 | Complete the signal table across both sides and at least three roles | Every row says confirmed, absent or unreliable. None is left as Verify |
| P0-A6 | List every enemy-related field and compare it with what the screen shows | Each is classified in `policy.yaml` |
| P0-A7 | Frame rate: GSI off, on at `0.5`, on at `0.1` | Loss is under 3% for the setting you choose |
| P0-A8 | WGC and DXcam: capture time, CPU use, frame rate | One is chosen, with numbers recorded |

**B. Integration:** none, because nothing comes before it. Instead, check that all `F-REC` recordings open, contain a continuous game clock and hold no Steam ID.

**C. Regression:** none.

#### Phase 1: Core pipeline

**A. Standalone (`F-SYN`, `F-EDGE`)**

| ID | Test | Pass when |
|---|---|---|
| P1-A1 | Valid message with the right token | Accepted, reply under 20 ms |
| P1-A2 | Wrong token, wrong `Host`, broken JSON, oversized body | Each is rejected, and the service keeps running |
| P1-A3 | Message with missing fields | Fields become unknown, never zero or false |
| P1-A4 | Message with Red fields and with an invented field | Neither appears in state, logs, recording or output |
| P1-A5 | Same message sent 10 times | No duplicate events |
| P1-A6 | Item moved, combined, sold and bought | Four different, correct events |
| P1-A7 | Each lifecycle case in section 5.3 | Correct state. Spectating turns coaching off |
| P1-A8 | Messages stop for 15 seconds, then resume | State becomes stale, then recovers on the next message |
| P1-A9 | 50 messages per second for 5 minutes | Memory stays flat, newest state wins, recorder loses nothing |

**B. Integration with Phase 0**

| ID | Test | Pass when |
|---|---|---|
| P1-B1 | Replay every `F-REC` recording twice | Final state and event list are identical both times |
| P1-B2 | Replay at 1x and at 50x | Identical results |
| P1-B3 | Compare final state with the end-of-game screen noted in Phase 0 | Hero, level, items, K/D/A and last hits match |
| P1-B4 | Every field found in Phase 0 is checked against `policy.yaml` | No unclassified field |
| P1-B5 | *Manual:* a live bot game | Recording made live replays to the same final state |

**C. Regression:** Phase 0 recording checks.

#### Phase 2: Knowledge and dashboard

**A. Standalone (`F-PACK`, `F-OD`, saved `MatchState` examples)**

| ID | Test | Pass when |
|---|---|---|
| P2-A1 | Validate the full current patch pack | Unique IDs, all recipe parts exist, recipe costs add up |
| P2-A2 | Items removed in 7.42, such as Javelin and Khanda | Absent from the 7.42a pack |
| P2-A3 | Load two patch versions together | Each returns its own values |
| P2-A4 | Unknown hero and unknown item | Shown as unknown, no crash |
| P2-A5 | OpenDota success, rate limit, timeout and malformed reply | Cached, waited, retried and set aside, in that order |
| P2-A6 | Statistics with a small sample | Sample size shown, value pulled toward neutral |
| P2-A7 | Dashboard with saved states: normal, stale, unknown fields, backend down | Each is readable and clearly different |
| P2-A8 | Timers against a table of expected times, including a pause | All correct. No timer runs while paused |
| P2-A9 | Phone access without a pairing code | Refused |

**B. Integration with Phases 0 and 1**

| ID | Test | Pass when |
|---|---|---|
| P2-B1 | Look up every hero, item and ability name in `F-REC` | 100% resolve, or are on a reviewed exceptions list |
| P2-B2 | Replay a match into the dashboard | Gold, items and clock match the recording at 20 checkpoints |
| P2-B3 | Update received to screen change | Under 200 ms at the 95th percentile |
| P2-B4 | Confirm screen: set role, mode and a wrong hero, then correct it | State updates, and the correction is kept |
| P2-B5 | Restart the backend mid-replay | Dashboard reconnects and shows the current state |
| P2-B6 | *Manual:* a bot game with the dashboard open | Usable throughout, frame-rate limit met |

**C. Regression:** `--through 2`.

#### Phase 3: Item engine

**A. Standalone (`F-PACK`, fixed blueprint)**

| ID | Test | Pass when |
|---|---|---|
| P3-A1 | Owned, unbuildable, vetoed or conflicting items | Never recommended |
| P3-A2 | One unit test for each threat and answering item tag | The need appears, and the right items cover it |
| P3-A3 | Add an item that already covers the threat | Similar items lose score |
| P3-A4 | Same state for five roles | Weights apply, and the ordering differs where expected |
| P3-A5 | Finish-time estimate at several incomes, including zero | Correct, and "unknown" at zero income |
| P3-A6 | Late game where a purchase would remove buyback | "Keep gold" is offered |
| P3-A7 | Empty lineup, no role, no inventory | Reduced advice with its unknowns listed, no crash |
| P3-A8 | Same input 100 times | Identical output |
| P3-A9 | Item scenarios in `F-GOLD` | All acceptable, zero forbidden answers |

**B. Integration with Phases 0 to 2**

| ID | Test | Pass when |
|---|---|---|
| P3-B1 | Replay `F-REC` through the pipeline, full pack and engine | Every recommended item exists in the patch and is not owned |
| P3-B2 | Buy the recommended item in the recording | Advice moves on at the next update |
| P3-B3 | Tap an enemy item during a replay | Advice or its reasons change, marked "entered" |
| P3-B4 | Swap one enemy hero on the confirm screen | Advice changes where the counter depended on that hero |
| P3-B5 | Load an outdated patch pack | Warning is shown on the advice |
| P3-B6 | Count recommendation changes over a full match | No flicker: no change without an inventory, gold, lineup or time reason |
| P3-B7 | *Manual:* reviewer rates 50 recommendations from recordings | At least 40 (80%) reasonable |

**C. Regression:** `--through 3`.

#### Phase 4: Blueprint

**A. Standalone (`F-PACK`, `F-DRAFT`, written event lists)**

| ID | Test | Pass when |
|---|---|---|
| P4-A1 | One clear draft per win-condition template | The matching template is chosen |
| P4-A2 | A draft that lacks a template's requirement | That template is not chosen |
| P4-A3 | Same draft for five roles | Same team plan, five different jobs |
| P4-A4 | Swap the two teams | "We win by" and "they win by" swap |
| P4-A5 | Each hard trigger in section 7.2 | Plan is reviewed, and the reason is recorded |
| P4-A6 | Small back-and-forth changes | Plan does not flip |
| P4-A7 | Only 7 of 10 heroes known | Plan is produced, with the missing heroes stated |
| P4-A8 | *Manual:* reviewer checks all 40 drafts | Primary or backup accepted in at least 30 (75%) |

**B. Integration with Phases 0 to 3**

| ID | Test | Pass when |
|---|---|---|
| P4-B1 | Replay `F-REC` from draft to end | A plan exists within 5 seconds of confirming heroes |
| P4-B2 | Item advice with the real blueprint in place of the fixed one | Phase 3 scenarios still pass |
| P4-B3 | Change the plan mid-replay | The item engine receives it, and reasons mention the new plan |
| P4-B4 | Search each replay for contradictions, such as "fight now" with "farm the far lane" | None |
| P4-B5 | Count plan changes per match | At most one in ten minutes without a hard trigger |
| P4-B6 | Tap "Roshan died" and "enemy tower fell" | Timers and plan both update |
| P4-B7 | ***MVP test, manual:*** 5 bot games, one per role, then 20 normal games within the rollout order in section 3.4 | No crash, no Red data, frame-rate limit met, notes kept for each game |

**C. Regression:** `--through 4`. Tag this version as the MVP baseline.

#### Phase 5: Live coaching

**A. Standalone (written state sequences, fixed blueprint)**

| ID | Test | Pass when |
|---|---|---|
| P5-A1 | Four cases per detector: should fire, should not fire, just under the limit, signal missing | Fires only in the first case |
| P5-A2 | Every detector across five roles | Matches the role packs, including detectors that are switched off |
| P5-A3 | Five alerts at the same moment | Only the most important is shown |
| P5-A4 | Alerts during a simulated fight | Silent, then relevant ones are released or expire |
| P5-A5 | Same condition for 10 minutes | No repeat unless something changed |
| P5-A6 | Two ignored alerts of one kind | The third goes to the review |
| P5-A7 | Alert expires before it can be shown | Never shown |
| P5-A8 | Voice engine missing or muted | Text still works |

**B. Integration with Phases 0 to 4**

| ID | Test | Pass when |
|---|---|---|
| P5-B1 | Replay `F-REC` in all three modes | At most one unprompted message per minute |
| P5-B2 | *Manual:* review 100 alerts against the recordings | At least 80 correct |
| P5-B3 | *Manual:* list missed mistakes in three recordings | Each is logged as a new test, or marked "not visible live" |
| P5-B4 | Compare alerts with item advice and blueprint | No contradictions |
| P5-B5 | Turn on each Amber detector's policy switch, then off | Active only while on. Off by default |
| P5-B6 | Pause, disconnect or go stale mid-replay | Advice stops and resumes correctly |
| P5-B7 | Event received to alert shown | Under 200 ms at the 95th percentile |
| P5-B8 | *Manual:* 10 games with feedback buttons | Useful to not useful is at least 3 to 1 |

**C. Regression:** `--through 5`.

#### Phase 6: Explanations and overlay

**A. Standalone (fake LLM, saved recommendations)**

| ID | Test | Pass when |
|---|---|---|
| P6-A1 | LLM reply names a hero, item, number or time not in the evidence | Rejected, template shown |
| P6-A2 | LLM reply changes the recommended action | Rejected, template shown |
| P6-A3 | Broken JSON, timeout, no network, spending cap reached | Template shown, no delay to advice |
| P6-A4 | A template exists for every recommendation and alert type | 100% covered |
| P6-A5 | Inspect outgoing LLM requests | No Steam ID, player names or chat |
| P6-A6 | Overlay window over a test window | Click-through, never takes keyboard focus, hides on hotkey |
| P6-A7 | Overlay at each resolution and scale you use | Text readable, no important game HUD covered |

**B. Integration with Phases 0 to 5**

| ID | Test | Pass when |
|---|---|---|
| P6-B1 | Replay `F-REC` with the LLM on and off | Decisions, order and timing are identical |
| P6-B2 | *Manual:* check 200 real explanations against their evidence | Zero unsupported claims |
| P6-B3 | Dashboard, voice and overlay together | All show the same advice |
| P6-B4 | Close or crash the overlay | Everything else continues |
| P6-B5 | Turn the overlay's policy switch off | The overlay does not start |
| P6-B6 | *Manual:* bot game in Borderless Window with the overlay | Frame-rate limit met, no lost clicks |

**C. Regression:** `--through 6`.

#### Phase 7: Review and habits

**A. Standalone (`F-OD`, saved alerts)**

| ID | Test | Pass when |
|---|---|---|
| P7-A1 | Import parsed, unparsed, missing and private matches | Parsed ones import. The others give a clear message and retry where useful |
| P7-A2 | One hand-annotated match | Deaths, items and fights found at the right times |
| P7-A3 | A death caused by something the player could not have known | Labelled unlucky, not a mistake |
| P7-A4 | Habits with 2 games and with 20 | "Not enough games yet", then a trend |
| P7-A5 | Mixed roles and heroes | Never compared as if they were the same |
| P7-A6 | Export, then delete everything | Export opens. After deletion no file or database row remains |

**B. Integration with Phases 0 to 6**

| ID | Test | Pass when |
|---|---|---|
| P7-B1 | Match one of your live recordings with its replay | Gold, last hits, items and deaths agree within a small stated tolerance |
| P7-B2 | Score that game's live alerts using the full replay | Each is marked right, wrong or missed |
| P7-B3 | **Leak test:** give a live match replay-only data about the enemy | Live engines cannot access it |
| P7-B4 | Set a focus habit from past games | Live alerts lean toward it in the next replay |
| P7-B5 | Turn live mode off completely | Review still works from a match ID |
| P7-B6 | *Manual:* reviewer checks the three key moments in 10 matches | At least 24 of 30 (80%) agreed |

**C. Regression:** `--through 7`.

#### Phase 8: Screen reading

**A. Standalone (`F-IMG`)**

| ID | Test | Pass when |
|---|---|---|
| P8-A1 | At least 500 labelled crops, not used for tuning | At least 98% correct, under 0.5% wrong, the rest unknown |
| P8-A2 | Alternative portraits, dimmed icons, HDR, colour-blind settings | No wrong answers. "Unknown" is acceptable |
| P8-A3 | Hero or item not in the library | Unknown |
| P8-A4 | Resolution or HUD scale changed | Detected, and recalibration requested |
| P8-A5 | Capture and recognition time on your PC | Within section 5.7 |
| P8-A6 | Check the disk after a session | No full frames saved |

**B. Integration with Phases 0 to 7**

| ID | Test | Pass when |
|---|---|---|
| P8-B1 | Draft portraits fill the confirm screen | Correct, and still editable |
| P8-B2 | Screen reading disagrees with your manual entry | Your entry wins |
| P8-B3 | Select an enemy holding a counter-relevant item | Item advice updates within 0.6 seconds |
| P8-B4 | Same match with manual entry and with screen reading | Same final item facts and advice |
| P8-B5 | Freeze or kill the capture process | GSI advice continues, screen source shown as down |
| P8-B6 | Policy switch off | No capture session is created |
| P8-B7 | *Manual:* bot game with everything running | Frame-rate limit met |

**C. Regression:** `--through 8`.

#### Phase 9: Release

**A. Standalone (clean Windows 10 and Windows 11 machines)**

| ID | Test | Pass when |
|---|---|---|
| P9-A1 | Install without developer tools | Works, and the signature is valid |
| P9-A2 | Steam in a non-default library folder | GSI folder is found, consent asked before writing |
| P9-A3 | Uninstall | App and GSI file are gone. User data is kept or removed as chosen |
| P9-A4 | Upgrade from the previous version with real data | Nothing lost. A failed upgrade restores the backup |
| P9-A5 | Scan the build for input, injection or memory-reading libraries | None |

**B. Integration with all phases**

| ID | Test | Pass when |
|---|---|---|
| P9-B1 | Run the full automated suite against the installed build | All pass |
| P9-B2 | Three full matches in a row without restarting | Memory stable, no slowdown |
| P9-B3 | Kill the backend mid-match | Recovers, and the match continues |
| P9-B4 | Patch-day rehearsal (section 11.4) with a changed pack | Warning, rebuild, validation and scenarios all work |
| P9-B5 | Kill switch | All live features stop at once, and review still works |
| P9-B6 | *Manual:* a person who has never seen the app installs it and plays a bot game | Succeeds using only the written instructions |

**C. Regression:** `--through 9`.

#### Phase 10: Machine learning (optional)

**A. Standalone (fixed dataset)**

| ID | Test | Pass when |
|---|---|---|
| P10-A1 | Every training row has a source that permits this use | 100% |
| P10-A2 | Look for the same match in training and test data | None |
| P10-A3 | Look for features that were not known at decision time | None |
| P10-A4 | Train twice with the same settings | Same result within a stated tolerance |
| P10-A5 | Compare with the rules on held-out matches and on a later patch | Better on the chosen measure, for each role |
| P10-A6 | Calibration: of the choices given 70%, how many were right | Close to 70% |

**B. Integration with Phases 2, 3 and 7**

| ID | Test | Pass when |
|---|---|---|
| P10-B1 | Live features against training features for the same match | Identical |
| P10-B2 | Silent mode for at least 20 matches | Nothing shown to the player. Disagreements logged and reviewed |
| P10-B3 | Golden scenarios with the model active | Zero forbidden answers, because the rules still veto |
| P10-B4 | Model missing, slow or broken | Rules take over with no visible change |

**C. Regression:** `--through 10`.

### 11.7 Phase sign-off sheet

Copy this into `docs/test-reports/` for each phase:

``` text
Phase:            Date:             Dota patch:        App commit:
Stage A:  passed __ / __      Stage B:  passed __ / __      Stage C:  passed __ / __
Manual tests done by:
Frame rate:  without app ____   with app ____   loss ____ %
Exit gate met (section 10):   yes / no
Policy check, no Red data:    yes / no
Known problems accepted, and why:
Decision:  proceed / fix first / stop
```

---

## 12. Storage and interfaces

**SQLite tables (start small):** `settings`, `matches`, `events`, `user_entries`, `recommendations`, `feedback`, `blueprint_versions`, `reviews`, `habits`, `build_statistics`. Use WAL mode and batched writes. Recordings are compressed files referenced from `matches`. Patch packs stay as files in Git, where changes are easy to review.

**Local API**

``` text
POST /gsi                      GSI only, token required
GET  /api/health               data freshness, patch status, policy status
GET  /api/match/current        state, blueprint, recommendations
POST /api/match/setup          role, mode, heroes
POST /api/match/entry          enemy or ally item, tower, Roshan
POST /api/feedback             useful / not useful
GET  /api/reviews/{match_id}
WS   /ws                       one stream: state, blueprint, recommendation, health
```

All messages carry a schema version. Incompatible versions are rejected with a clear error.

---

## 13. Risks

| Risk | Likelihood | Impact | Response |
|---|---|---|---|
| Valve restricts GSI or treats coaching apps as cheating | Low to medium, unknowable | Severe: account ban | Sections 3.2 to 3.4, kill switch, post-game mode stands alone |
| GSI exposes less than expected | Medium | High | Phase 0 before any investment, manual entry |
| Advice is confidently wrong | High at first | High: teaches bad habits | Expert-reviewed scenarios, unknowns shown, feedback, strength bands |
| Too much noise | High | High: you stop using it | Attention rules, one focus habit |
| Patches break the knowledge | Certain | Medium | Data packs, patch-day workflow |
| OpenDota limits or gaps | Medium | Medium | Cache, prebuilt statistics file, recordings of your own games |
| Frame-rate loss | Medium | Medium | Measured in Phase 0, lower GSI rate, no overlay |
| Scope too large for one person | High | High | MVP is Phases 0 to 4. Everything later is optional |

---

## 14. First sprint

The goal is the Phase 0 decision and the start of Phase 1. No coaching logic yet.

1. Try two existing tools and write down what is missing for you.
2. Set up GSI and the capture script.
3. Record one demo and three bot games.
4. Complete the signal table and the first `policy.yaml`.
5. Measure frame rate, GSI rates and both capture methods.
6. Read the rules, record the decision, choose fork or build.
7. Create the repository and CI, and move the capture script into the receiver, filter and recorder.
8. Build the replayer and a plain page showing hero, clock, gold and items from a recording.

**Done when:** with Dota closed, you can replay a recorded game and watch your own hero's state change on the page, and you have a written go or no-go on live mode.

---

## 15. Decisions still open

1. **Which role and heroes do you play most?** Those get detailed notes first. The five carries from v1.0 (Sven, Spectre, Phantom Assassin, Slark, Juggernaut) remain the default until you say otherwise.
2. **Second monitor, phone or overlay?** An overlay-only setup makes the Amber overlay decision much more important.
3. **Personal use or public release?** Personal use removes most of Phase 9 and simplifies data licensing.
4. **Fork or build?** Decide in Phase 0.

---

## 16. Success

- After 20 games you still have it switched on.
- You can say how your team wins, without looking, by the end of the draft.
- Your next-item choices increasingly match the advice *before* you read it.
- The focus habit improves over comparable games.
- No live feature uses information you could not have had yourself.

MMR is worth tracking but is not the main measure. It is noisy and depends on nine other players.

---

## Appendix: Sources

Checked December 2026. Project pages describe their authors' own findings, so confirm them in Phase 0.

- **[S1]** Dota2ProTracker terms of service: <https://dota2protracker.com/terms-of-service>
- **[S2]** `damaso1123/dota-coach`, GSI limits (written from public documentation, not yet tested on a real match): <https://github.com/damaso1123/dota-coach>
- **[S3]** `chinzorigts/dota-coach`, GSI covers your own hero, enemy items and positions not sent: <https://github.com/chinzorigts/dota-coach>
- **[S4]** `seeyoul8r/dotaibuff_bot`, minimap, draft and building observations from recordings: <https://github.com/seeyoul8r/dotaibuff_bot>
- **[S5]** `elieabouaad/DotaAssistant`, event and status data for both teams, game mode not reported: <https://github.com/elieabouaad/DotaAssistant>
- **[S6]** Valve's February 2023 ban announcement, as reported: <https://gamedeveloper.com/business/valve-uses-honeypot-to-catch-and-permanently-ban-40-000-cheaters-in-dota>
- **[S7]** GSI setup and frame-rate note: <https://github-wiki-see.page/m/MrBean355/dota2-gsi/wiki/Dota-2-Setup>, and launch option history: <https://dota2.fandom.com/wiki/Launch_Options>
- **[S8]** WiseDraft, Borderless Window requirement. It reads draft portraits from the screen, not from GSI: <https://wisedraft.online/>
- **[S9]** Highground, fair-play statement: <https://highgroundcoach.app/>
- **[S10]** Overplus bans: <https://hawk.live/posts/what-is-overplus-dota-2>
- **[S11]** Profiles hidden during the draft: <https://topgaming.gg/2023/02/27/overwolf-will-no-longer-work-in-dota-2/>
- **[S12]** Patch 7.42 and 7.42a summary: <https://happygamer.com/dota-2-patch-notes-7-42-198224/>
- **[S13]** Capture border setting: <https://learn.microsoft.com/en-us/uwp/api/windows.graphics.capture.graphicscapturesession.isborderrequired>
- `windows-capture`: <https://pypi.org/project/windows-capture>, `DXcam`: <https://github.com/ra1nty/DXcam>
- OpenDota API: <https://docs.opendota.com/>

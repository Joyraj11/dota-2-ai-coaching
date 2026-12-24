# Dota 2 AI Coach — Development Roadmap v3.0

**Version:** 3.0  
**Revision date:** 24 December 2026  
**Baseline:** Existing `main`, Phases 0–3  
**Reference documents:** `dota2_ai_coach_development_plan_v2.2.md` and `phase-progress.md`  
**Target:** Personal Windows desktop application  
**Primary objective:** A real-time, role-aware Dota 2 coach that recommends what the player should do next and explains why.

---

## 1. Purpose of this revision

This revision makes one important architectural change:

> **Itemisation is a decision domain inside the Decision Intelligence Engine. It is not a separate top-level engine.**

Buying an item, saving gold, completing a component, joining a fight, farming, pushing, teleporting and taking an objective are all gameplay decisions. They should be evaluated using the same match context, team blueprint, strategic priorities, risk model and recommendation policy.

Item-specific knowledge and logic remain modular. The item evaluator still understands recipes, item effects, counter-items, build progression and purchase constraints. However, it proposes and evaluates item-related actions as part of the unified decision system. It does not independently publish a competing recommendation stream.

Phases 0–3 remain the implementation baseline. The revised roadmap changes the work after Phase 4 and renumbers the later phases to make the unified Decision Intelligence Engine an explicit development milestone.

## 2. Product vision

During a live match, the coach should understand the current game well enough to help answer:

1. What is our team's win condition?
2. What is the enemy team's win condition, based only on information we are permitted to use?
3. What is my role responsible for at this point in the game?
4. Should I fight, farm, push, defend, rotate, retreat or teleport?
5. Which objective should the team prepare for?
6. Should I buy an item, complete a component, save gold or preserve buyback?
7. Which action has the highest value right now, given the team's plan?
8. Am I repeating a mistake that I can still correct?
9. What should I focus on improving?

The coach must not produce a constant stream of low-value messages. It should select a small number of timely, actionable recommendations and show the evidence and uncertainty behind them.

### Product principles

- **One decision system:** Itemisation, combat, farming, movement and objectives are decision domains within one engine.
- **Blueprint-led:** Recommendations should support the team's win condition and the player's role.
- **Evidence-led:** Every recommendation must be traceable to observed, entered or derived facts. Assumptions must be labelled.
- **Deterministic core:** Candidate generation, constraints, scoring and arbitration should be testable and reproducible.
- **LLM as a bounded component:** A local model may propose or rank item candidates and a language model may explain validated advice, but neither may bypass the unified decision policy.
- **Uncertainty is visible:** The system must be able to abstain or say that it lacks enough information.
- **Replay-driven development:** Important decisions must be reproducible from recorded match data.
- **Fair-play first:** Only permitted information may enter live decision-making. No game-memory reading, DLL injection, client modification, input automation, hidden enemy information or anti-cheat evasion.

---

## 3. Current implementation baseline

The progress record dated 24 December 2026 reports that Phases 0–3 are on `main`, through merged PRs #1–#9. It also records that PRs #10–#12 are open and unmerged.

| Area | Current state |
|---|---|
| GSI capture and filtering | Implemented; Phase 0 PC validation completed with the limitations documented in the progress record |
| Match-state pipeline | Implemented; Phase 1 code merged; some PC sign-off checks remain unrecorded |
| Recorder and replayer | Implemented; deterministic replay is part of the foundation |
| Patch knowledge and dashboard | Implemented; Phase 2 code merged; bot-game dashboard check remains unrecorded |
| Item recommendations | Phase 3 scoring engine is on `main` |
| Local model for item selection | PR #12, open and unmerged; requires installation and PC testing |
| Match blueprint | Not started |
| Unified Decision Intelligence Engine | Not yet implemented as a unified system |
| Live mistake coaching | Not started |
| Explanation layer, voice and overlay | Not started; overlay remains Amber and disabled |
| Post-game review and habit tracking | Not started |
| Screen reading | Not started; Amber |
| Release engineering | Out of scope while the application remains personal |
| Training a custom ML model | Optional and not started |

### 3.1 Outstanding stabilisation work

Before substantial Phase 4/5 work:

1. Record the remaining Phase 1 PC checks if they have not already been completed: live bot-game replay, pause longer than 15 seconds and spectating.
2. Record the Phase 2 bot-game dashboard check and phone-access-off check.
3. Install Ollama and `qwen2.5:7b` on the target PC and test PR #12.
4. Run representative item scenarios, including the Earthshaker retests documented in the progress file.
5. Record whether PR #12 is accepted, revised or rejected. Do not treat an open PR as part of `main`.
6. Keep the Phase 3 reviewer-quality gate visible. It is still pending in the progress record.

The local model test is a dependency-management and integration task, not evidence that the unified decision engine already exists.

---

## 4. Target architecture

Keep the existing single-process Python architecture. Do not introduce microservices merely to implement the new decision system. The receiver, fair-play filter, state reducer, recorder, replayer and dashboard remain the foundation.

```text
                         DOTA 2
                            |
                            v
                      GSI Receiver
                            |
                            v
                     Fair-play Filter
                            |
                 +----------+----------+
                 |                     |
                 v                     v
              Recorder             State Reducer
                                       |
                                       v
                                  Match State
                                       |
                  +--------------------+-------------------+
                  |                    |                   |
                  v                    v                   v
             Blueprint           Patch Knowledge      User Entries
                  |                    |                   |
                  +--------------------+-------------------+
                                       |
                                       v
                                  Match Context
                                       |
                                       v
                       DECISION INTELLIGENCE ENGINE
                 +-------------------------------------------+
                 | Candidate generators / decision domains  |
                 |                                           |
                 |  - Itemisation and gold management        |
                 |  - Combat: fight / join / retreat          |
                 |  - Farming and lane pressure               |
                 |  - Movement, rotation and teleport         |
                 |  - Objectives and defence                  |
                 |  - Power-spike and timing decisions        |
                 |                                           |
                 | Domain evaluators + shared constraints     |
                 | Shared ranking, arbitration and confidence |
                 +-------------------------------------------+
                                       |
                                       v
                              Selected Recommendation
                                       |
                                       v
                               Attention Manager
                                       |
                                       v
                               Explanation Layer
                                       |
                                       v
                             Dashboard / Voice
                                       |
                               Optional Overlay
```

The blueprint is upstream of the Decision Intelligence Engine. It provides strategic context; it does not independently issue gameplay commands.

### 4.1 Responsibilities

**Match-state reducer**  
Maintains current match state from permitted inputs. It remains a pure, deterministic function.

**Blueprint**  
Describes how each team is trying to win, the player's role responsibilities and the conditions that would justify changing the plan.

**Decision Intelligence Engine**  
Generates candidate actions across all supported decision domains, evaluates them against common strategic criteria and selects the most useful recommendation.

**Decision-domain evaluators**  
Provide specialised knowledge for items, combat, farming, movement and objectives. These are internal modules, not separate top-level recommendation engines.

**Attention manager**  
Determines when to present the selected recommendation, suppresses repetition and enforces message limits.

**Explanation layer**  
Explains a validated recommendation without changing it or inventing evidence.

**Dashboard, voice and optional overlay**  
Present the same recommendation through different channels.

### 4.2 Architectural rule

There must be one recommendation arbitration point. Domain modules may create candidates and attach domain-specific evaluations, but they must not independently publish competing advice to the dashboard or voice channel.

### 4.3 Real-time path

The latency-sensitive path should use the latest valid state. If an evaluator falls behind, stale snapshots may be skipped for live advice while recordings remain intact. External model calls must not block state updates or the first usable recommendation.

---

## 5. Phase 4 — Match Blueprint v1

**Priority:** Critical  
**Purpose:** Give the coach a strategic understanding of the draft and each team's win condition before it makes detailed gameplay recommendations.

### 5.1 Blueprint output

For each match, generate:

- Our team's primary win condition.
- Our team's backup win condition.
- Enemy team's primary and backup win conditions, based only on permitted information.
- Responsibilities for positions 1–5.
- Important hero and item power spikes.
- Preferred fight conditions.
- Objective priorities.
- Timing expectations.
- Weaknesses and risks.
- Conditions that should trigger a plan revision.

The blueprint must work for any hero. Detailed hero notes may improve quality but cannot be a prerequisite for producing a baseline plan.

### 5.2 Team composition profiles

Represent each team's composition with structured features such as:

| Dimension | Meaning |
|---|---|
| Damage profile | Physical, magical or mixed |
| Fight profile | Teamfight, pick-off, skirmish or split pressure |
| Tempo | Early-, mid- or late-game preference |
| Initiation | Reliable, conditional or limited initiation |
| Disable | Single-target and area control |
| Push | Tower and high-ground pressure |
| Sustain | Healing and prolonged-fight capability |
| Save | Ability to protect or reposition teammates |
| Scaling | Relative late-game potential |
| Map control | Ability to control areas and objectives |

Build these features from patch-aware hero and ability knowledge. Avoid maintaining a large set of manually written draft-specific exceptions.

### 5.3 Win-condition templates

Implement the eight win-condition templates specified in the original v2.2 plan. Each template should be versioned and contain:

- Selection conditions.
- Required team characteristics.
- Role-specific responsibilities.
- Timing expectations.
- Strengths and weaknesses.
- Conditions for success.
- Conditions that invalidate or weaken the plan.

Templates may be combined where the draft supports more than one viable route to victory. Keep the selected primary and backup plans explicit.

### 5.4 Role translation

Translate the selected plan into responsibilities for positions 1–5. These responsibilities must be draft- and game-dependent, not generic fixed descriptions.

For example, a position 1 may be asked to prioritise a specific power spike before grouping, while another draft may require earlier participation. The blueprint should explain what makes that responsibility appropriate.

### 5.5 Live revision

Do not change the blueprint on every state update. Define explicit revision triggers, such as:

- Major objective outcomes.
- Important power-spike changes.
- Significant changes in the team's ability to execute its current plan.
- Major changes in available resources or match conditions.

Every revision should retain the previous plan, new plan, timestamp and trigger. The system should be able to explain why the plan changed.

### 5.6 Dashboard

Add a Match Blueprint section showing:

1. Our win condition.
2. Enemy win condition.
3. My role's current responsibility.
4. Current strategic phase.
5. Next objective or preparation priority.
6. Conditions that would change the plan.

Keep this readable at a glance. The player should understand the plan within a few seconds.

### 5.7 Phase 4 testing and exit gate

- Create 40 varied draft scenarios.
- Review primary and backup plans.
- Include all five roles and a broad hero sample.
- Test unknown, missing and manually corrected information.
- Replay recorded matches to evaluate plan stability.
- Verify that plan changes have recorded triggers.
- Verify that the blueprint is available to downstream decision domains.

**Exit gate:**

- Reviewer agrees with the primary or backup plan in at least 75% of 40 varied drafts.
- No plan flips more than once in ten minutes without a hard trigger in recorded games.
- Baseline blueprint generation works for any hero.
- Replay produces reproducible blueprint history.
- Dashboard displays the current plan and its revision reason.

---

## 6. Phase 5 — Unified Decision Intelligence Engine

**Priority:** Critical  
**Purpose:** Make all major gameplay recommendations through one system. Itemisation is the first decision domain to integrate, not a separate engine.

### 6.1 Decision domains

The initial engine should support these domains:

| Domain | Example decisions |
|---|---|
| Itemisation and gold | Buy an item, complete a component, save gold, preserve buyback, choose between item paths |
| Combat | Fight, join a fight, initiate, disengage or avoid a fight |
| Farming and lane pressure | Farm a lane, farm a camp, push a wave, leave an unsafe area |
| Movement | Rotate, group, hold position, move towards an objective |
| Teleport | TP to help, TP defensively, preserve TP, do not TP |
| Objectives | Play for a tower, Roshan, Tormentor or defence |
| Power spikes and timing | Fight now, wait for a key item, use an available timing window |

Start with a limited set of well-tested decisions. Do not attempt to support every possible Dota decision in the first implementation.

### 6.2 Unified decision workflow

For each decision cycle:

1. Read the latest valid match state and blueprint.
2. Build a compact decision context with provenance for each fact.
3. Identify which decision domains are relevant.
4. Generate a small set of plausible candidate actions.
5. Apply hard constraints and domain-specific validation.
6. Evaluate candidates using common strategic criteria.
7. Resolve conflicts and compare actions with compatible time horizons.
8. Select one recommendation or abstain if the evidence is insufficient.
9. Attach evidence, confidence, expected benefit, risks and reconsideration conditions.
10. Pass the selected recommendation to the attention manager.

### 6.3 Shared evaluation criteria

Every candidate should be evaluated against common criteria:

- Alignment with our team's blueprint.
- Alignment with the player's role responsibilities.
- Expected economic value, where relevant.
- Expected combat or objective value, where relevant.
- Risk of death or losing map control.
- Opportunity cost.
- Resource requirements, including gold, health, mana, cooldowns and teleport availability.
- Power-spike and timing alignment.
- Information quality and confidence.

Use hard constraints and vetoes before ranking. Do not rely on a weighted score to override a clearly invalid or unsafe candidate.

### 6.4 Comparing actions with different time horizons

A retreat recommendation for an immediate threat and a decision to save for a long-term item are not directly comparable as if they were identical actions.

The engine should therefore:

- Classify recommendations by urgency and decision horizon.
- Resolve immediate survival or critical event decisions before long-horizon optimisation.
- Evaluate strategic actions over an explicit horizon, such as the next wave, next objective window or next power spike.
- Avoid presenting a long-horizon item optimisation when an urgent immediate action should take priority.
- Avoid repeatedly replacing a valid longer-term recommendation with small state fluctuations.

### 6.5 Itemisation as a decision domain

The existing Phase 3 work becomes the starting point for the itemisation domain. Its item knowledge remains modular, but the result must enter the unified candidate evaluation and arbitration process.

The itemisation domain should generate candidates such as:

- Buy a specific item.
- Complete a component.
- Follow one of several plausible item paths.
- Delay a purchase and save gold.
- Preserve buyback gold.
- Buy a situational or defensive item.
- Reject an item because it is unsuitable or redundant.

Item-specific evaluation should consider:

- Hero and role.
- Current inventory and item progression.
- Available gold and purchase constraints.
- Recipe and component completion.
- Enemy lineup and entered enemy items.
- Threats the player can reasonably know about.
- Team blueprint and role responsibility.
- Upcoming fight or objective timing.
- Whether the item solves an unmet need or duplicates an existing capability.
- Opportunity cost and buyback considerations.
- Confidence and completeness of the information.

The item domain must be able to recommend waiting or saving, not just name another item.

### 6.6 PR #12 and the local item model

The local Ollama model (`qwen2.5:7b`) from PR #12 should be treated as a specialised item-candidate component behind a stable interface.

Its role may include proposing or ranking plausible item candidates using the current state and OpenDota purchase statistics as context. The unified Decision Intelligence Engine remains responsible for validating those candidates, considering strategic fit, comparing them with alternatives such as saving gold, and deciding whether an item recommendation should be surfaced now.

The local model must not:

- Bypass item vetoes or purchase constraints.
- Invent enemy items or unavailable facts.
- Override the blueprint without an explicit, validated reason.
- Publish directly to the dashboard or voice channel.
- Block decisions in other domains while it is loading or responding.

Keep the documented model-missing behaviour. Do not silently reintroduce rejected hand-written scoring rules as a fallback. If the model is unavailable and no approved item-selection path exists, report that item advice is unavailable while allowing other decision domains to continue.

### 6.7 Other domain evaluators

**Combat evaluator**

Evaluates whether to join, initiate, continue or disengage. It should use available health, mana, abilities, cooldowns, inventory, team context, known enemy information and blueprint requirements. It must not assume hidden enemy positions or unavailable enemy resources.

**Farming evaluator**

Evaluates available farming and lane-pressure choices using the player's state, timing, role, known map context and strategic responsibilities. It should consider safety and opportunity cost without pretending unreliable minimap data is accurate.

**Movement and teleport evaluator**

Evaluates whether to rotate, group, hold position or teleport. TP recommendations must consider the value of the destination, timing, available resources, opportunity cost and confidence in the information.

**Objective evaluator**

Evaluates whether to prepare for, take, defend or trade objectives. It should use validated objective timers and observed/entered state, with uncertainty made explicit where events are not confirmed.

### 6.8 Candidate and recommendation contracts

Use versioned structured objects. Exact implementation names can follow the repository's existing conventions.

A candidate should carry at least:

- Candidate ID and schema version.
- Decision domain and action type.
- Action description and target, where applicable.
- Decision horizon and urgency class.
- Preconditions and hard constraints.
- Expected benefits and costs.
- Risk factors.
- Evidence references and fact provenance.
- Assumptions, clearly labelled.
- Confidence and reasons for uncertainty.

A final recommendation should carry at least:

- Recommendation ID and schema version.
- Selected action.
- Why now.
- Expected benefit.
- Main risk or trade-off.
- Supporting evidence.
- Confidence band.
- Conditions that should trigger reconsideration.
- Timestamp and relevant blueprint version.

### 6.9 First vertical slices

Implement in this order:

**Slice A — Item decision integration**

- Wrap the existing Phase 3 item logic behind the item-domain interface.
- Adapt the PR #12 local-model work to return structured item candidates or a ranked candidate set.
- Add shared validation and constraints.
- Compare buying, completing a component, saving gold and preserving buyback.
- Send item advice through the central recommendation output only.

**Slice B — Fight or Farm**

- Generate fight, farm, push and reposition candidates.
- Evaluate them against the blueprint, resources, risk and timing.
- Return one recommendation with a reason and reconsideration condition.

**Slice C — TP or Don't TP**

- Evaluate the value of joining or defending against the opportunity cost of teleporting.
- Make uncertainty about destination state explicit.

**Slice D — Objective decisions**

- Evaluate preparation, commitment, defence and trade decisions around validated objectives.

Do not implement all slices simultaneously. Each slice must have replay fixtures and reviewed scenarios before the next is added.

### 6.10 First example: Fight or Farm

The engine may produce candidates such as:

- Join the current fight.
- Continue farming.
- Push a lane and force a response.
- Move towards the team without committing.

It then evaluates each candidate against the blueprint, player state, items, timing, resources, known enemy information and risk. The example below is illustrative only:

```text
Recommendation: Continue farming

Reason:
The team is not currently positioned for a favourable fight.
Your next major item is close, and completing it supports the current blueprint.

Reconsider when:
The team groups or a high-value objective opportunity appears.

Confidence: Moderate
```

### 6.11 Decision history and replay

For each decision cycle worth recording, retain:

- Match timestamp and state snapshot reference.
- Blueprint version.
- Candidate actions and evaluation outputs.
- Selected recommendation or abstention.
- Evidence and assumptions.
- Confidence.
- Whether the player marked it useful, not useful or ignored it, where available.
- Later outcome for post-game evaluation.

Do not infer that an action was correct merely because the team won the fight or the match. Outcome review must account for context and selection bias.

### 6.12 Phase 5 testing and exit gate

- Unit-test every domain's candidate generation and constraints.
- Add golden scenarios for item, fight/farm, TP and objective choices.
- Verify item advice changes sensibly with the role, lineup, entered items, inventory and blueprint.
- Verify domain modules cannot publish competing recommendations.
- Verify urgent actions take precedence over long-horizon suggestions when justified.
- Verify the engine abstains when essential information is missing or unreliable.
- Replay the same recording repeatedly and confirm deterministic outputs for deterministic inputs.
- Test local-model missing, slow, malformed and unavailable states.
- Confirm that failure in the item model does not stop other decision domains.
- Review recommendations with a human reviewer and record disagreements.
- Measure decision latency and end-to-end event-to-dashboard latency.

**Exit gate:**

- Item decisions are integrated under the same candidate and recommendation contracts as other decisions.
- The engine supports the initial item, Fight-or-Farm, TP and objective slices, or explicitly documents any slice deferred from the first MVP.
- No domain publishes independent competing advice.
- Candidate and final recommendation evidence is inspectable.
- Core golden scenarios pass with zero hard-constraint violations.
- Replay results are reproducible.
- Human review establishes a documented quality baseline before the 20-game MVP play period.

### 6.13 MVP gate

The revised MVP is complete when the application can:

- Follow and record a live match using the existing foundation.
- Generate a role-aware blueprint for both teams.
- Evaluate itemisation as part of unified decision-making.
- Make a useful first set of strategic decisions, starting with Fight or Farm and adding TP/objective decisions as they pass validation.
- Present one prioritised recommendation with evidence, confidence and a reason.

After the MVP exit gates pass, play at least 20 games with it. Use that period to identify which decisions are genuinely useful and which need reordering or redesign.

---

## 7. Phase 6 — Live Mistake Coaching

**Priority:** High  
**Purpose:** Detect actionable mistakes and missed opportunities using the same blueprint and decision context.

### 7.1 Detector framework

Every detector should define:

- Detector ID and version.
- Supported roles and decision domains.
- Required signals and fact provenance.
- Trigger conditions.
- Severity and confidence.
- Cooldown and suppression conditions.
- Recommendation or corrective action.
- Evidence and explanation template.

A detector should not fire from assumed information alone. If an important signal is missing or unreliable, the detector should abstain.

### 7.2 Initial detectors

Start with a small, reviewable set:

| Detector | Example |
|---|---|
| Poor farming pace | Last-hit pace is below an appropriate benchmark |
| Unsafe farming | Player is taking a risk that can be identified from available information |
| Missed power spike | Player is not exploiting a validated timing window |
| Unnecessary commitment | Player commits to a low-value action given the known context |
| Missed objective opportunity | A favourable objective window is available |
| Delayed item timing | Item progression is materially behind a suitable benchmark |
| Repeated poor TP decision | Teleports repeatedly have low strategic value or high opportunity cost |

A detector should be tied to a decision domain and blueprint responsibility where possible. Avoid generic alerts that cannot explain why the behaviour was wrong in this match.

### 7.3 Role packs

Build baseline packs for positions 1–5. Begin with a deeper position 1 pack and baseline coverage for the other roles. Add hero-specific refinements on top of role-level logic rather than creating five separate systems for every hero.

### 7.4 Attention manager

The attention manager is mandatory before frequent live alerts are enabled. It should:

- Rank alerts by urgency, impact and confidence.
- Suppress duplicates and repeated low-value alerts.
- Apply per-detector and per-message cooldowns.
- Respect pauses, stale states and unsupported modes.
- Prevent contradictory recommendations.
- Prefer one actionable recommendation over several generic observations.
- Enforce the initial limit of at most one unprompted message per minute.

### 7.5 Feedback

Add Useful and Not useful controls. Store feedback against the recommendation, detector, domain and relevant blueprint version.

### 7.6 Phase 6 testing and exit gate

- Review at least 100 alerts against saved recordings.
- Log missed mistakes and distinguish them from mistakes that were not observable live.
- Compare alerts with blueprint and decision recommendations.
- Verify Amber detectors are off unless explicitly enabled.
- Test pause, disconnect and stale-state behaviour.
- Measure event-to-alert latency.
- Run a 10-game feedback period.

**Exit gate:**

- At least 80% of reviewed alerts are correct.
- The message limit is never exceeded.
- Useful ratings outnumber not useful ratings by at least 3:1.
- Alerts do not contradict the blueprint or unified decision engine.
- The alert latency target is met.

---

## 8. Phase 7 — Explanations, Voice and Optional Overlay

**Priority:** Medium for explanations and voice; optional for overlay  
**Purpose:** Communicate validated recommendations clearly without changing their meaning.

### 8.1 Explanation layer

The explanation layer receives a structured recommendation and evidence bundle, then produces a concise explanation.

It must not:

- Change the selected action.
- Invent heroes, items, numbers, positions or timings.
- Present assumptions as observed facts.
- Add unsupported tactical claims.
- Block the first usable recommendation while waiting for a model.

Every recommendation and alert type must have a deterministic template. Invalid model output, timeout, unavailable model or failed validation must result in the template being used.

### 8.2 Voice

Use voice for important recommendations only, such as an urgent retreat, a high-value fight decision or an objective timing. Do not read every dashboard update aloud.

### 8.3 Overlay

The overlay remains Amber and disabled by default. Before implementation:

- Record a written risk decision.
- Revisit applicable Valve/Steam rules.
- Measure Exclusive Fullscreen versus Borderless Window.
- Compare a lightweight shell with Electron on resource use and frame rate.
- Confirm it cannot interfere with game input.

If approved, keep it in a separate process, click-through and without keyboard focus. The dashboard must remain fully usable without it.

### 8.4 Phase 7 testing and exit gate

- Validate generated explanations against their evidence.
- Reject replies that change recommendations or introduce unsupported facts.
- Test broken JSON, timeout and model-unavailable behaviour.
- Verify that the application behaves identically with the explanation model on and off.
- Compare dashboard, voice and overlay outputs.
- Test overlay failure and policy-off behaviour.
- Review 200 explanations.

**Exit gate:**

- Zero unsupported claims in 200 reviewed explanations.
- Decisions, order and timing are identical with the LLM on and off.
- Templates cover every recommendation and alert type.
- Overlay failure cannot stop the rest of the application.
- Frame-rate limit remains satisfied before any real-match overlay use.

---

## 9. Phase 8 — Post-game Review and Habits

**Priority:** Medium  
**Purpose:** Turn recorded matches and permitted replay data into useful feedback about recurring decisions.

### 9.1 Match review

Use permitted OpenDota imports and parsed replay data. Review:

- Deaths and their context.
- Farming and lane decisions.
- Fight, retreat and teleport decisions.
- Item timings and item-path choices.
- Objective decisions.
- Missed power spikes.
- Important moments where a different action may have been better.

Every finding must link to a match timestamp and supporting evidence.

### 9.2 Strict live/replay separation

Replay data may contain information that was not available to the player during the match. Maintain separate interfaces and data permissions:

- Live decision engine: permitted live information only.
- Post-game review engine: permitted replay information for retrospective analysis.

Replay-only information must never enter live recommendations. Add an explicit leak test for this boundary.

### 9.3 Habit tracking

Track recurring patterns rather than judging a player from one isolated event. Examples include:

- Joining unfavourable fights.
- Farming too long after a power spike.
- Repeatedly farming unsafe areas.
- Delaying important defensive items.
- Failing to convert kills into objectives.
- Low-value teleport usage.

Compare similar roles, heroes and game situations. Do not create trends until there are enough comparable games.

### 9.4 Focus habit

Use past matches to suggest one improvement focus for the next game. The focus can influence the priority of relevant live coaching, but it must not override urgent safety or high-value strategic recommendations.

### 9.5 Phase 8 testing and exit gate

- Import parsed, unparsed, missing and private matches and handle each clearly.
- Validate one hand-annotated match.
- Ensure unlucky or unavoidable deaths are not incorrectly labelled as mistakes.
- Compare two-game and 20-game habit views.
- Test mixed roles and heroes.
- Test export and delete-everything.
- Compare live recordings with replay results.
- Verify replay-only information cannot leak into live decisions.
- Review key moments in 10 matches.

**Exit gate:**

- Every finding links to a match time.
- Replay/live comparisons meet documented tolerances.
- Trends are hidden until there are enough comparable games.
- Export works and deletion removes all relevant local data.
- Live mode can be disabled without breaking post-game review.

---

## 10. Phase 9 — Screen Reading (Amber, Optional)

**Priority:** Optional  
**Purpose:** Reduce manual entry for selected information without inferring hidden information.

### Step 9a — Draft portraits

Read draft portraits from permitted screen regions to reduce manual hero entry. Require an Amber decision before enabling it.

### Step 9b — Selected enemy item bar

Read the item bar of an enemy explicitly selected by the player. Do not infer hidden enemy items or reveal information not available to the player.

### Testing and exit gate

- Compare Windows Graphics Capture and DXcam.
- Test icon matching on the user's own screenshots.
- Collect at least 500 crops.
- Target at least 98% correct readings and fewer than 0.5% wrong readings; remaining uncertain cases should be reported as unknown.
- Allow the user to correct every reading.
- Measure frame-rate and resource impact.
- Obtain a separate Amber decision for each enabled capability.

---

## 11. Phase 10 — Optional Machine Learning

**Priority:** Optional; do not start until the entry conditions are met.

This phase is separate from using Ollama for item candidate generation or using an LLM to word explanations.

### Entry conditions

- Thousands of permitted parsed matches are available.
- A specific decision problem has been identified where the current engine performs poorly.
- A measured rules-based baseline exists.
- Training and evaluation can be separated by match and patch.

### Approach

1. Begin with gradient-boosted trees for a clearly defined prediction task.
2. Add calibration checks and uncertainty handling.
3. Compare against the existing rules and decision baseline.
4. Run the model silently beside the existing engine.
5. Review disagreements before allowing any model output to influence recommendations.
6. Keep hard constraints and policy checks in force.

Do not assume that observed professional actions prove causality. Replay datasets show the chosen action and observed outcome, not what would have happened after every unchosen alternative.

### Exit criteria

- Model performance is measured against a documented baseline.
- Evaluation split prevents match and patch leakage.
- Calibration is acceptable for the intended use.
- Silent-mode disagreements are reviewed.
- No model can bypass hard constraints or fair-play filtering.

---

## 12. Phase 11 — Release Quality (Out of Scope for Personal Use)

This phase is not required while the application remains personal. Revisit it only if distribution to other people becomes a goal.

Potential work includes signed installer, clean uninstall including GSI configuration, updates, database migration and backup, crash recovery, patch-day workflow and a plain-language fair-play page.

Personal use still requires the fair-play filter, kill switch, data controls and a fresh review of applicable Valve/Steam rules before enabling live features.

---

## 13. Recommended implementation sequence

| Order | Workstream | Priority |
|---:|---|---|
| 1 | Complete outstanding Phase 1–3 checks and test PR #12 on the PC | High |
| 2 | Phase 4: Team profiles and blueprint templates | Critical |
| 3 | Phase 4: Role translation and live blueprint revision | Critical |
| 4 | Phase 5: Unified decision contracts and arbitration | Critical |
| 5 | Phase 5: Integrate itemisation as the first decision domain | Critical |
| 6 | Phase 5: Fight-or-Farm vertical slice | Critical |
| 7 | Phase 5: TP and objective decision slices | High |
| 8 | Complete Phase 4/5 review gates and MVP play period | Critical |
| 9 | Phase 6: Attention manager and first mistake detectors | High |
| 10 | Phase 6: Role-specific detector packs and feedback | High |
| 11 | Phase 7: Explanation validation and voice | Medium |
| 12 | Phase 8: Post-game review and habits | Medium |
| 13 | Phase 7: Overlay, only after written Amber decision | Optional |
| 14 | Phase 9: Screen reading | Optional |
| 15 | Phase 10: Machine-learning experiments | Optional |

---

## 14. Initial development sprints

These are work packages, not calendar commitments. Each sprint ends with tests and a review before the next begins.

### Sprint 0 — Stabilise the baseline

- Complete outstanding PC checks from Phases 1 and 2.
- Test PR #12 on the target PC.
- Record Phase 3 status and remaining reviewer gate.
- Establish a clean regression baseline.

**Deliverable:** A documented, reproducible baseline branch.

### Sprint 1 — Blueprint data model

- Define team composition features.
- Define the blueprint schema and versioning.
- Implement the eight win-condition templates.
- Define role responsibilities and revision triggers.

**Deliverable:** Blueprint generation for a set of test drafts.

### Sprint 2 — Blueprint evaluation

- Create 40 varied draft scenarios.
- Review primary and backup plans.
- Add role-coverage and plan-stability tests.
- Record reviewer feedback.

**Deliverable:** Reviewed blueprint engine.

### Sprint 3 — Live blueprint

- Connect blueprint generation to match state.
- Implement justified revision triggers.
- Add the blueprint to the dashboard.
- Record plan revisions during replay.

**Deliverable:** Live, replayable match blueprint.

### Sprint 4 — Unified decision framework

- Define decision domains and candidate contracts.
- Define shared constraints, evidence and confidence representation.
- Implement common ranking and arbitration.
- Implement abstention and decision history.

**Deliverable:** A framework that can accept candidates from multiple domains and publish one selected recommendation.

### Sprint 5 — Itemisation integration

- Wrap existing Phase 3 item logic behind the item-domain interface.
- Adapt the local model behind a candidate interface.
- Integrate shared constraints and blueprint context.
- Compare buying, completing a component, saving gold and preserving buyback.
- Remove independent item recommendation publication.

**Deliverable:** Itemisation operating as a domain within the unified Decision Intelligence Engine.

### Sprint 6 — Fight or Farm

- Generate fight, farm, push and reposition candidates.
- Evaluate candidates against blueprint, resources, risk and timing.
- Add replay fixtures and reviewed scenarios.
- Display the selected recommendation and evidence.

**Deliverable:** First live non-item strategic decision.

### Sprint 7 — TP and objective decisions

- Add TP candidate generation and opportunity-cost evaluation.
- Add objective preparation, take, defend and trade candidates.
- Validate uncertainty and hidden-information boundaries.

**Deliverable:** Initial movement and objective decision coverage.

### Sprint 8 — MVP integration and play period

- Test consistency across blueprint and decision domains.
- Complete Phase 4 and Phase 5 exit gates.
- Run the 20-game MVP play period.
- Use player feedback to prioritise the next work.

**Deliverable:** First usable strategic coach.

### Sprint 9 onwards — Live coaching

- Implement the attention manager.
- Add the first reviewed detectors.
- Expand role packs.
- Add useful/not-useful feedback and voice.

**Deliverable:** Live mistake coaching with validated alert quality.

---

## 15. Engineering standards and quality gates

Every new capability should follow these standards:

1. Keep the state reducer deterministic.
2. Use versioned schemas for state, candidates and recommendations.
3. Store evidence references behind every recommendation.
4. Make decisions reproducible from recordings.
5. Apply the fair-play policy before information reaches any engine.
6. Do not allow assumed information to trigger urgent alerts.
7. Do not allow LLM output to change the selected action.
8. Keep external model calls outside the latency-sensitive path.
9. Add standalone, integration and replay regression tests.
10. Record a written phase sign-off report.
11. Ensure domain evaluators cannot independently publish competing advice.
12. Keep model failure isolated to the domain that depends on that model.

### Initial performance targets

| Operation | Target |
|---|---:|
| Decision evaluation | Under 100 ms, as an initial engineering target |
| Event-to-alert display | Under 200 ms at p95, consistent with the existing plan |
| LLM explanation | Asynchronous; must not delay the first usable recommendation |

These are targets to measure, not claims about current performance. Adjust only with recorded measurements and an explicit decision.

---

## 16. Risks and controls

| Risk | Control |
|---|---|
| Item evaluator and other domains disagree | One central candidate arbitration point |
| Long-horizon item advice competes with urgent action | Decision horizons and urgency classes |
| Wrong strategic advice | Reviewed scenarios, evidence, confidence and abstention |
| Excessive alerts | Attention manager and message limits |
| Missing enemy information | Manual entry and explicit unknown state |
| LLM invents information | Evidence validation and deterministic templates |
| Patch changes break knowledge | Versioned patch packs and regression tests |
| Replay information leaks into live mode | Strict separation of live and review data |
| Valve/Steam policy risk | Fair-play filtering, kill switch and fresh policy review |
| Scope becomes too large | Complete the blueprint and unified decision MVP before optional features |

The application is personal-use software, and Valve has not approved it. Passing technical tests does not establish permission for live ranked use. Reassess the applicable rules before enabling new live capabilities.

---

## 17. Definition of success

The first major success milestone is not an overlay, voice assistant or sophisticated ML model.

It is this:

> During a live match, the coach understands the draft, knows the team's win condition, understands the player's role and can evaluate different gameplay actions through one unified decision system.

It should be able to recommend, with a clear reason and appropriate confidence:

- Whether to fight or farm.
- Whether to teleport or stay.
- Whether to push, rotate or group.
- Which objective to prepare for.
- Whether to buy an item, complete a component or save gold.
- When to wait for a power spike.

The item recommendation must not be an independent stream. It must compete and cooperate with other candidate actions inside the same decision framework.

The coach should also know when it does not have enough information to recommend an action confidently.

**Immediate next milestone:** Phase 4 — Match Blueprint v1. After the blueprint has passed its draft and stability gates, implement Phase 5 — Unified Decision Intelligence Engine, integrating the existing item functionality as its first decision domain.

---

## Appendix A — Mapping from the previous phase numbering

The implementation progress document describes the original v2.2 phase numbering. This roadmap changes the numbering after Phase 4 to make the unified Decision Intelligence Engine an explicit phase.

| Previous v2.2 phase | Roadmap v3.0 phase |
|---|---|
| Phases 0–3 | Phases 0–3 (unchanged) |
| Phase 4 — Blueprint | Phase 4 — Blueprint (unchanged) |
| Phase 5 — Live mistake coaching | Phase 6 — Live Mistake Coaching |
| Phase 6 — Explanations and overlay | Phase 7 — Explanations, Voice and Optional Overlay |
| Phase 7 — Post-game review | Phase 8 — Post-game Review and Habits |
| Phase 8 — Screen reading | Phase 9 — Screen Reading |
| Phase 9 — Release quality | Phase 11 — Release Quality |
| Phase 10 — Machine learning | Phase 10 — Optional Machine Learning |

The new Phase 5 — Unified Decision Intelligence Engine is inserted after the blueprint. Update repository docs and sign-off references when this numbering is adopted, so old and new phase identifiers are not mixed.

## Appendix B — Architectural decision record

**Decision:** Itemisation is a decision domain within the Decision Intelligence Engine, not a separate top-level engine.

**Reason:** Item purchases, saving gold, fight participation, farming, movement and objective play compete for the same limited resources and must be evaluated against the same match strategy. Separate recommendation engines can produce contradictory advice.

**Consequences:**

- Existing item-specific knowledge and logic remain modular.
- Item candidates use the same structured candidate and evidence contracts as other domains.
- One central evaluator and arbitration layer selects the recommendation.
- The local item model is an internal candidate source, not the final decision authority.
- Item advice is delivered through the same attention and explanation path as all other recommendations.
- The Phase 3 implementation is reused and adapted rather than discarded.
